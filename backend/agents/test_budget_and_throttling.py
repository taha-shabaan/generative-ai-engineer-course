from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from agents.identity import VISITOR_COOKIE_NAME, sign_visitor_id
from agents.models import HubUser, Run


class BurstThrottleApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_throttle_test_1',
        )
        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.owner.visitor_id)

    def tearDown(self):
        cache.clear()

    @override_settings(
        REST_FRAMEWORK={
            'DEFAULT_THROTTLE_CLASSES': [
                'agents.throttling.VisitorBurstThrottle',
            ],
            'DEFAULT_THROTTLE_RATES': {
                'visitor_burst': '2/min',
                'visitor_sustained': '100/hour',
            },
            'EXCEPTION_HANDLER': 'agents.throttling.custom_exception_handler',
        }
    )
    def test_rapid_burst_returns_structured_429_with_correlation_and_retry_guidance(self):
        for _ in range(2):
            resp = self.client.get('/api/models', HTTP_X_CORRELATION_ID='cor_burst_ok')
            self.assertEqual(resp.status_code, 200)

        throttled = self.client.get('/api/models', HTTP_X_CORRELATION_ID='cor_burst_429')
        self.assertEqual(throttled.status_code, 429)
        self.assertEqual(throttled['X-Correlation-ID'], 'cor_burst_429')
        self.assertIn('Retry-After', throttled)

        body = throttled.json()
        self.assertEqual(body['code'], 'RATE_LIMITED')
        self.assertEqual(body['id_correlation'], 'cor_burst_429')
        self.assertEqual(body['error_class'], 'transient')
        self.assertIn('retry_after_seconds', body)
        self.assertGreaterEqual(int(body['retry_after_seconds']), 1)


def _catalog_with_cloud_and_ollama() -> dict:
    return {
        'cloud': [
            {
                'id': 'gemini-2.5-flash',
                'name': 'Gemini 2.5 Flash',
                'provider': 'Google',
                'tier': 'cloud',
                'runtime': 'cloud',
                'available': True,
                'capabilities': {'tools': True, 'vision': True, 'fast': True, 'reasoning': False},
                'context_window': '1M',
            },
        ],
        'local': [
            {
                'id': 'ollama/qwen2.5:14b',
                'name': 'qwen2.5:14b',
                'provider': 'Ollama',
                'tier': 'local',
                'runtime': 'ollama',
                'available': True,
                'capabilities': {'tools': True, 'vision': False, 'fast': False, 'reasoning': False},
                'context_window': '32K',
            },
        ],
        'local_runtime': {'status': 'online', 'engine': 'ollama'},
    }


class BudgetCapAndOllamaExemptionTests(APITestCase):
    def setUp(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_budget_test_1',
        )
        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.owner.visitor_id)

    def tearDown(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()

    @override_settings(
        BUDGET_USER_DAILY_USD=0.05,
        BUDGET_USER_MONTHLY_USD=1.00,
        BUDGET_GLOBAL_DAILY_USD=10.00,
        BUDGET_GLOBAL_MONTHLY_USD=100.00,
        BUDGET_ESTIMATED_TURN_USD=0.01,
    )
    def test_exhausted_budget_blocks_paid_cloud_with_402_and_allows_ollama_at_zero_cost(self):
        from agents.budget import record_budget_spend

        # Exhaust user daily cap ($0.05)
        record_budget_spend(user_id=str(self.owner.id), amount_usd=Decimal('0.050000'))

        with patch('agents.views.get_models_catalog', side_effect=_catalog_with_cloud_and_ollama), \
             patch('agents.views.stream_chat_completion') as mock_stream:
            blocked = self.client.post(
                '/api/chat',
                data={
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Hello cloud',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_budget_402',
            )
            mock_stream.assert_not_called()

        self.assertEqual(blocked.status_code, 402)
        self.assertEqual(blocked['X-Correlation-ID'], 'cor_budget_402')
        body = blocked.json()
        self.assertEqual(body['code'], 'BUDGET_CAP_EXCEEDED')
        self.assertEqual(body['id_correlation'], 'cor_budget_402')
        self.assertEqual(body['suggested_fallback_model_id'], 'ollama/qwen2.5:14b')
        self.assertEqual(body['breached_scope'], 'user_daily')
        self.assertIn('budget', body)
        self.assertIn('USD', body['budget']['user_daily']['currencies'])
        self.assertIn('EGP', body['budget']['user_daily']['currencies'])

        # Now send with local $0.00 Ollama model — must succeed and record Run with $0.00 cost
        def ok_ollama_stream(**kwargs):
            yield {'type': 'token.delta', 'delta': 'Local Ollama reply'}
            yield {'type': 'usage', 'input_tokens': 10, 'output_tokens': 5, 'cost_usd': '0.000000'}

        with patch('agents.views.get_models_catalog', side_effect=_catalog_with_cloud_and_ollama), \
             patch('agents.views.stream_chat_completion', side_effect=ok_ollama_stream):
            allowed = self.client.post(
                '/api/chat',
                data={
                    'agent_id': 'general',
                    'model_id': 'ollama/qwen2.5:14b',
                    'message': 'Hello local Ollama',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_ollama_ok',
            )
            self.assertEqual(allowed.status_code, 200)
            sse_body = b''.join(allowed.streaming_content).decode('utf-8')
            self.assertIn('turn.completed', sse_body)

        run = Run.objects.filter(id_correlation='cor_ollama_ok').first()
        self.assertIsNotNone(run)
        self.assertEqual(run.status, Run.STATUS_SUCCEEDED)
        self.assertEqual(run.cost_usd, Decimal('0.000000'))
        self.assertEqual(run.model_id, 'ollama/qwen2.5:14b')

    @override_settings(
        BUDGET_USER_DAILY_USD=5.00,
        BUDGET_USER_MONTHLY_USD=50.00,
        BUDGET_GLOBAL_DAILY_USD=0.02,
        BUDGET_GLOBAL_MONTHLY_USD=100.00,
        BUDGET_ESTIMATED_TURN_USD=0.01,
    )
    def test_global_daily_budget_cap_blocks_paid_turn_with_402(self):
        from agents.budget import record_budget_spend

        other_user = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_other_spender',
        )
        record_budget_spend(user_id=str(other_user.id), amount_usd=Decimal('0.020000'))

        with patch('agents.views.get_models_catalog', side_effect=_catalog_with_cloud_and_ollama), \
             patch('agents.views.stream_chat_completion') as mock_stream:
            blocked = self.client.post(
                '/api/chat',
                data={
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Global cap test',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_global_402',
            )
            mock_stream.assert_not_called()

        self.assertEqual(blocked.status_code, 402)
        self.assertEqual(blocked.json()['breached_scope'], 'global_daily')


class BudgetEndpointAndFxTests(APITestCase):
    def setUp(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_budget_api_1',
        )
        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.owner.visitor_id)

    def tearDown(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()

    @override_settings(
        BUDGET_USER_DAILY_USD=5.0,
        BUDGET_USER_MONTHLY_USD=50.0,
        BUDGET_GLOBAL_DAILY_USD=100.0,
        BUDGET_GLOBAL_MONTHLY_USD=1000.0,
        FX_ENABLED_CURRENCIES=['USD', 'EGP', 'EUR'],
        FX_STATIC_RATES={'USD': 1.0, 'EGP': 50.0, 'EUR': 0.92},
    )
    def test_get_budget_returns_canonical_usd_and_extensible_currencies(self):
        from agents.budget import record_budget_spend

        record_budget_spend(user_id=str(self.owner.id), amount_usd=Decimal('1.000000'))

        resp = self.client.get('/api/budget', HTTP_X_CORRELATION_ID='cor_budget_get')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['X-Correlation-ID'], 'cor_budget_get')
        data = resp.json()
        self.assertEqual(data['canonical_currency'], 'USD')
        self.assertEqual(data['enabled_currencies'], ['USD', 'EGP', 'EUR'])
        self.assertEqual(data['fx_source'], 'static_fallback')
        self.assertAlmostEqual(data['user_daily']['spent_usd'], 1.0)
        self.assertAlmostEqual(data['user_daily']['cap_usd'], 5.0)
        self.assertAlmostEqual(data['user_daily']['currencies']['EGP']['spent'], 50.0)
        self.assertAlmostEqual(data['user_daily']['currencies']['EUR']['spent'], 0.92)

    @override_settings(
        FX_ENABLED_CURRENCIES=['USD', 'EGP'],
        FX_STATIC_RATES={'USD': 1.0, 'EGP': 50.0},
    )
    def test_sync_fx_rates_updates_cache_and_falls_back_to_static_on_failure(self):
        from agents.budget import get_fx_rates, sync_fx_rates_to_cache
        from agents.tasks import sync_fx_rates

        # 1. Successful external FX fetch
        with patch(
            'agents.budget.urllib.request.urlopen',
            side_effect=RuntimeError('unused'),
        ), patch(
            'agents.tasks.sync_fx_rates_to_cache',
            wraps=lambda: sync_fx_rates_to_cache(
                fetcher=lambda _url: {'rates': {'USD': 1.0, 'EGP': 52.5}}
            ),
        ):
            res = sync_fx_rates()
        self.assertEqual(res['source'], 'external_api')
        self.assertAlmostEqual(res['rates']['EGP'], 52.5)
        rates, source = get_fx_rates()
        self.assertEqual(source, 'redis')
        self.assertAlmostEqual(rates['EGP'], 52.5)

        # 2. Failed external FX fetch falls back to static rates without raising
        cache.clear()
        with patch('agents.budget.urllib.request.urlopen', side_effect=OSError('network down')):
            fallback_res = sync_fx_rates()
        self.assertEqual(fallback_res['source'], 'static_fallback')
        self.assertAlmostEqual(fallback_res['rates']['EGP'], 50.0)

    def test_redis_lua_budget_gate_blocks_when_redis_configured(self):
        from unittest.mock import MagicMock

        mock_redis = MagicMock()
        mock_script = MagicMock(return_value=[0, 'global_monthly', 0, 0, 0, 1_000_000_000])
        mock_redis.register_script.return_value = mock_script
        mock_redis.get.return_value = None

        with patch('agents.budget.get_redis_client', return_value=mock_redis), \
             patch('agents.views.get_models_catalog', side_effect=_catalog_with_cloud_and_ollama), \
             patch('agents.views.stream_chat_completion') as mock_stream:
            blocked = self.client.post(
                '/api/chat',
                data={
                    'agent_id': 'general',
                    'model_id': 'gemini-2.5-flash',
                    'message': 'Redis Lua gate',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_redis_lua_402',
            )
            mock_stream.assert_not_called()

        self.assertEqual(blocked.status_code, 402)
        self.assertEqual(blocked.json()['breached_scope'], 'global_monthly')
        mock_redis.register_script.assert_called_once()
        mock_script.assert_called_once()


class CostRollupTaskTests(APITestCase):
    def setUp(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_rollup_test_1',
        )

    def test_rollup_daily_usd_costs_aggregates_runs_and_syncs_budget(self):
        from django.utils import timezone
        from agents.models import DailyCostRollup
        from agents.tasks import rollup_daily_usd_costs

        Run.objects.create(
            id_correlation='cor_r1',
            owner=self.owner,
            agent_id='general',
            model_id='gemini-2.5-flash',
            run_kind=Run.KIND_TURN,
            status=Run.STATUS_SUCCEEDED,
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
            cost_usd=Decimal('0.125000'),
        )
        Run.objects.create(
            id_correlation='cor_r2',
            owner=self.owner,
            agent_id='general',
            model_id='ollama/qwen2.5:14b',
            run_kind=Run.KIND_TURN,
            status=Run.STATUS_SUCCEEDED,
            input_tokens=80,
            output_tokens=40,
            total_tokens=120,
            cost_usd=Decimal('0.000000'),
        )

        today = timezone.now().date()
        result = rollup_daily_usd_costs(target_date=today.isoformat())
        self.assertEqual(result['date'], today.isoformat())
        self.assertEqual(Decimal(result['global_cost_usd']), Decimal('0.125000'))

        user_rollup = DailyCostRollup.objects.get(date=today, owner=self.owner)
        self.assertEqual(user_rollup.total_cost_usd, Decimal('0.125000'))
        self.assertEqual(user_rollup.run_count, 2)
        self.assertEqual(user_rollup.total_tokens, 270)

        global_rollup = DailyCostRollup.objects.get(date=today, owner__isnull=True)
        self.assertEqual(global_rollup.total_cost_usd, Decimal('0.125000'))


class ImageBudgetGatingAndLiveUsageTests(APITestCase):
    def setUp(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()
        self.owner = HubUser.objects.create(
            owner_type=HubUser.OWNER_PUBLIC,
            visitor_id='vis_image_budget_1',
        )
        self.client.cookies[VISITOR_COOKIE_NAME] = sign_visitor_id(self.owner.visitor_id)

    def tearDown(self):
        cache.clear()
        from agents.budget import reset_budget_store

        reset_budget_store()

    @override_settings(
        BUDGET_USER_DAILY_USD=0.05,
        BUDGET_USER_MONTHLY_USD=1.00,
        BUDGET_GLOBAL_DAILY_USD=10.00,
        BUDGET_GLOBAL_MONTHLY_USD=100.00,
        BUDGET_ESTIMATED_TURN_USD=0.01,
    )
    def test_image_agent_with_ollama_model_is_budget_gated_with_402_when_cap_exhausted(self):
        from agents.budget import record_budget_spend

        record_budget_spend(user_id=str(self.owner.id), amount_usd=Decimal('0.050000'))

        with patch('agents.views.get_models_catalog', side_effect=_catalog_with_cloud_and_ollama), \
             patch('agents.views.stream_chat_completion') as mock_stream:
            blocked = self.client.post(
                '/api/chat',
                data={
                    'agent_id': 'image',
                    'model_id': 'ollama/qwen2.5:14b',
                    'message': 'Draw a futuristic city',
                    'toggles': {'web_search': False, 'rag': False, 'voice_auto_speak': False},
                },
                format='json',
                HTTP_X_CORRELATION_ID='cor_img_budget_402',
            )
            mock_stream.assert_not_called()

        self.assertEqual(blocked.status_code, 402)
        body = blocked.json()
        self.assertEqual(body['code'], 'BUDGET_CAP_EXCEEDED')
        self.assertEqual(body['breached_scope'], 'user_daily')

    @override_settings(
        BUDGET_USER_DAILY_USD=5.00,
        BUDGET_USER_MONTHLY_USD=50.00,
        BUDGET_GLOBAL_DAILY_USD=100.00,
        BUDGET_GLOBAL_MONTHLY_USD=1000.00,
        BUDGET_ESTIMATED_TURN_USD=0.01,
    )
    def test_live_turn_records_usage_and_settles_budget_spend(self):
        from agents.budget import build_budget_snapshot
        from agents.turn_runner import TurnRunner

        class StubLlm:
            def stream(self, messages):
                yield type('Chunk', (), {'content': 'Live cloud response text'})()

        runner = TurnRunner(catalog_provider=_catalog_with_cloud_and_ollama)
        prepared = runner.prepare_turn(
            hub_user=self.owner,
            payload={
                'agent_id': 'general',
                'model_id': 'gemini-2.5-flash',
                'message': 'Summarize production hardening',
            },
            correlation_id='cor_live_usage_1',
        )

        with patch('agents.llm_factory.create_chat_model', return_value=StubLlm()):
            events = list(runner.stream_turn(prepared, correlation_id='cor_live_usage_1'))

        self.assertEqual(events[-1]['type'], 'turn.completed')
        run = Run.objects.get(run_id=prepared.run_id)
        self.assertGreater(run.input_tokens, 0)
        self.assertGreater(run.output_tokens, 0)
        self.assertEqual(run.total_tokens, run.input_tokens + run.output_tokens)
        self.assertGreater(run.cost_usd, Decimal('0.000000'))

        snapshot = build_budget_snapshot(user_id=str(self.owner.id))
        self.assertEqual(
            Decimal(str(snapshot['user_daily']['spent_usd'])),
            run.cost_usd,
        )


