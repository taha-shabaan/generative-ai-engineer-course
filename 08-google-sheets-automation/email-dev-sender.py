from __future__ import annotations

import logging
import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol, Sequence

from dotenv import find_dotenv, load_dotenv
from googleapiclient.discovery import build
from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, SystemMessage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_CHECKPOINT_FILE = Path("items.txt")
DEFAULT_SMTP_TIMEOUT_SECONDS = 30
SSL_SMTP_PORT = 465


# ---------------------------------------------------------------------------
# Configuration (Fail-Fast Environment Validation)
# ---------------------------------------------------------------------------

def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: '{name}'")
    return value


@dataclass(frozen=True)
class AppConfig:
    sheet_api_key: str
    spreadsheet_id: str
    sheet_name: str
    gemini_api_key: str
    sender_email: str
    sender_password: str
    recipient_email: str
    smtp_server: str
    smtp_port: int
    primary_model: str = "gemini-2.5-flash"
    fallback_model: str = "gemini-2.0-flash"
    checkpoint_path: Path = DEFAULT_CHECKPOINT_FILE

    @classmethod
    def from_env(cls) -> AppConfig:
        load_dotenv(find_dotenv())
        raw_port = _require_env("SMTP_PORT")
        try:
            smtp_port = int(raw_port)
        except ValueError as exc:
            raise ValueError(f"SMTP_PORT must be an integer, got '{raw_port}'.") from exc

        return cls(
            sheet_api_key=_require_env("SHEET_GOOGLE_KEY_API"),
            # Supports both corrected spelling and your existing .env key
            spreadsheet_id=(
                os.getenv("SPREADSHEET_ID") or _require_env("SPREED_SHEET_ID")
            ).strip(),
            sheet_name=_require_env("SHEET_NAME"),
            gemini_api_key=_require_env("GEMINI_API_KEY"),
            sender_email=_require_env("SENDER_EMAIL"),
            sender_password=_require_env("SENDER_PASSWORD"),
            recipient_email=_require_env("RECIPIENT_EMAIL"),
            smtp_server=_require_env("SMTP_SERVER"),
            smtp_port=smtp_port,
            primary_model=os.getenv("GEMINI_PRIMARY_MODEL", "gemini-2.5-flash"),
            fallback_model=os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.0-flash"),
        )


# ---------------------------------------------------------------------------
# Protocols (Dependency Inversion — Easy to Unit Test with Fakes)
# ---------------------------------------------------------------------------

class SheetReader(Protocol):
    def fetch_rows(self) -> list[list[str]]: ...


class CheckpointStore(Protocol):
    def get_last_row_count(self) -> int: ...
    def save_row_count(self, count: int) -> None: ...


class Summarizer(Protocol):
    def summarize(self, rows: Sequence[Sequence[str]]) -> str: ...


class EmailNotifier(Protocol):
    def send(self, subject: str, body: str) -> None: ...


# ---------------------------------------------------------------------------
# Concrete Adapters (Single Responsibility per External Dependency)
# ---------------------------------------------------------------------------

class GoogleSheetReader:
    def __init__(self, api_key: str, spreadsheet_id: str, sheet_name: str) -> None:
        self._api_key = api_key
        self._spreadsheet_id = spreadsheet_id
        self._sheet_name = sheet_name

    def fetch_rows(self) -> list[list[str]]:
        service = build("sheets", "v4", developerKey=self._api_key, cache_discovery=False)
        response = (
            service.spreadsheets()
            .values()
            .get(spreadsheetId=self._spreadsheet_id, range=self._sheet_name)
            .execute()
        )
        return response.get("values", [])


class FileCheckpointStore:
    def __init__(self, file_path: Path) -> None:
        self._file_path = file_path

    def get_last_row_count(self) -> int:
        if not self._file_path.exists():
            return 0
        raw = self._file_path.read_text(encoding="utf-8").strip()
        if not raw:
            return 0
        try:
            return max(0, int(raw))
        except ValueError:
            logger.warning("Corrupt checkpoint '%s'; resetting to 0.", raw)
            return 0

    def save_row_count(self, count: int) -> None:
        self._file_path.write_text(str(count), encoding="utf-8")


class GeminiSummarizer:
    SYSTEM_PROMPT = (
        "You are an analyst summarizing newly added Google Sheet rows for an email digest. "
        "Be concise, highlight key items using bullet points, and never invent missing values."
    )

    def __init__(self, api_key: str, primary_model: str, fallback_model: str) -> None:
        primary_llm = init_chat_model(
            model=primary_model,
            model_provider="google_genai",
            max_retries=5,
            api_key=api_key,
        )
        fallback_llm = init_chat_model(
            model=fallback_model,
            model_provider="google_genai",
            max_retries=3,
            api_key=api_key,
        )
        self._llm = primary_llm.with_fallbacks([fallback_llm])

    def summarize(self, rows: Sequence[Sequence[str]]) -> str:
        formatted_rows = "\n".join(" | ".join(map(str, row)) for row in rows)
        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=f"Summarize these new sheet entries:\n\n{formatted_rows}"),
        ]
        response = self._llm.invoke(messages)
        content = response.content if isinstance(response.content, str) else str(response.content)
        return content.strip() or "No summary generated."


class SmtpEmailNotifier:
    def __init__(
        self,
        smtp_server: str,
        smtp_port: int,
        sender_email: str,
        sender_password: str,
        recipient_email: str,
        timeout_seconds: int = DEFAULT_SMTP_TIMEOUT_SECONDS,
    ) -> None:
        self._smtp_server = smtp_server
        self._smtp_port = smtp_port
        self._sender_email = sender_email
        self._sender_password = sender_password
        self._recipient_email = recipient_email
        self._timeout_seconds = timeout_seconds

    def send(self, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self._sender_email
        msg["To"] = self._recipient_email
        msg["Subject"] = subject
        msg.set_content(body)

        if self._smtp_port == SSL_SMTP_PORT:
            with smtplib.SMTP_SSL(
                self._smtp_server, self._smtp_port, timeout=self._timeout_seconds
            ) as server:
                server.login(self._sender_email, self._sender_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(
                self._smtp_server, self._smtp_port, timeout=self._timeout_seconds
            ) as server:
                server.starttls()
                server.login(self._sender_email, self._sender_password)
                server.send_message(msg)

        logger.info("Email sent successfully to %s", self._recipient_email)


# ---------------------------------------------------------------------------
# Application Service (Core Workflow Orchestration)
# ---------------------------------------------------------------------------

class SheetDigestService:
    """Fetches new sheet rows, summarizes them, emails the digest, then checkpoints."""

    def __init__(
        self,
        reader: SheetReader,
        checkpoint: CheckpointStore,
        summarizer: Summarizer,
        notifier: EmailNotifier,
    ) -> None:
        self._reader = reader
        self._checkpoint = checkpoint
        self._summarizer = summarizer
        self._notifier = notifier

    def run(self) -> str | None:
        all_rows = self._reader.fetch_rows()
        last_count = self._checkpoint.get_last_row_count()

        # Guard against sheet rows being deleted since the last run
        if len(all_rows) < last_count:
            logger.warning(
                "Sheet row count (%d) is smaller than checkpoint (%d); resetting checkpoint.",
                len(all_rows),
                last_count,
            )
            last_count = 0

        new_rows = all_rows[last_count:]
        if not new_rows:
            logger.info("No new rows found (total rows: %d). Skipping email.", len(all_rows))
            return None

        logger.info("Found %d new row(s). Generating summary...", len(new_rows))
        summary = self._summarizer.summarize(new_rows)

        subject = f"Google Sheet Digest: {len(new_rows)} New Item(s)"
        self._notifier.send(subject=subject, body=summary)

        # Persist checkpoint ONLY after summary and email succeed
        self._checkpoint.save_row_count(len(all_rows))
        return summary


# ---------------------------------------------------------------------------
# Composition Root
# ---------------------------------------------------------------------------

def build_digest_service(config: AppConfig) -> SheetDigestService:
    return SheetDigestService(
        reader=GoogleSheetReader(
            api_key=config.sheet_api_key,
            spreadsheet_id=config.spreadsheet_id,
            sheet_name=config.sheet_name,
        ),
        checkpoint=FileCheckpointStore(config.checkpoint_path),
        summarizer=GeminiSummarizer(
            api_key=config.gemini_api_key,
            primary_model=config.primary_model,
            fallback_model=config.fallback_model,
        ),
        notifier=SmtpEmailNotifier(
            smtp_server=config.smtp_server,
            smtp_port=config.smtp_port,
            sender_email=config.sender_email,
            sender_password=config.sender_password,
            recipient_email=config.recipient_email,
        ),
    )


# def main() -> None:
#     config = AppConfig.from_env()
#     service = build_digest_service(config)
#     summary = service.run()
#     if summary:
#         print(summary)
#
#
# if __name__ == "__main__":
#     main()
