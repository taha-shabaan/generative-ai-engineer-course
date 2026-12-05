import { apiRequest } from './client';
import { pollRunUntilSettled, type PollRunOptions } from './runs';
import type { BulkEmailAcceptedDto } from '../types/api';
import type { BulkEmailReportResult } from '../types/domain';

export async function enqueueBulkEmailReport(
  params: {
    recipients: string[];
    subject: string;
    body: string;
  },
  pollOptions?: PollRunOptions,
): Promise<BulkEmailReportResult> {
  const accepted = await apiRequest<BulkEmailAcceptedDto>('/api/email/bulk-report', {
    method: 'POST',
    body: params,
    signal: pollOptions?.signal,
  });
  const settled = await pollRunUntilSettled(accepted.run_id, pollOptions);
  const result = settled.result;
  return {
    runId: settled.runId,
    mode: String(result.mode ?? 'sandbox'),
    simulated: Boolean(result.simulated),
    sentCount: Number(result.sent_count ?? 0),
    failedCount: Number(result.failed_count ?? 0),
    recipients: Array.isArray(result.recipients) ? result.recipients.map(String) : [],
  };
}
