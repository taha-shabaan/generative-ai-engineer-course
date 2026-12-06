from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Protocol

import gspread
from dotenv import find_dotenv, load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain.tools import tool

HEADER_ROW_INDEX = 1
FIRST_DATA_ROW_INDEX = 2


# ---------------------------------------------------------------------------
# 1. Fail-Fast Configuration
# ---------------------------------------------------------------------------

def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: '{name}'")
    return value


@dataclass(frozen=True)
class AppConfig:
    service_account_file: str
    spreadsheet_id: str
    sheet_name: str
    gemini_api_key: str
    model_name: str = "gemini-4-hydrogen"

    @classmethod
    def from_env(cls) -> AppConfig:
        load_dotenv(find_dotenv())
        return cls(
            service_account_file=_require_env("GOOGLE_SERVICE_ACCOUNT_FILE"),
            spreadsheet_id=_require_env("SPREADSHEET_ID"),
            sheet_name=os.getenv("SHEET_NAME", "Sheet1").strip(),
            gemini_api_key=_require_env("GEMINI_API_KEY"),
            model_name=os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip(),
        )


# ---------------------------------------------------------------------------
# 2. Repository Abstraction (Dependency Inversion Principle)
# ---------------------------------------------------------------------------

class SheetRepository(Protocol):
    def get_headers(self) -> list[str]: ...
    def read_all_rows(self) -> list[dict[str, Any]]: ...
    def append_row(self, row_data: dict[str, Any]) -> dict[str, Any]: ...
    def update_cell(self, row_number: int, column_name: str, new_value: Any) -> dict[str, Any]: ...


# ---------------------------------------------------------------------------
# 3. Concrete Google Sheets Adapter (Single Responsibility)
# ---------------------------------------------------------------------------

class GSpreadSheetRepository:
    """Encapsulates all Google Sheets API read, write, and update operations."""

    def __init__(
        self,
        service_account_file: str,
        spreadsheet_id: str,
        sheet_name: str,
    ) -> None:
        client = gspread.service_account(filename=service_account_file)
        # open_by_key stays stable even if someone renames the spreadsheet
        spreadsheet = client.open_by_key(spreadsheet_id)
        self._worksheet = spreadsheet.worksheet(sheet_name)

    def get_headers(self) -> list[str]:
        headers = [h.strip() for h in self._worksheet.row_values(HEADER_ROW_INDEX)]
        if not any(headers):
            raise ValueError("Row 1 is empty. Add column headers to your sheet first.")
        return headers

    def read_all_rows(self) -> list[dict[str, Any]]:
        records = self._worksheet.get_all_records()
        # Attach the exact 1-based Google Sheet row number so updates stay accurate
        return [
            {"row_number": row_num, **record}
            for row_num, record in enumerate(records, start=FIRST_DATA_ROW_INDEX)
        ]

    def append_row(self, row_data: dict[str, Any]) -> dict[str, Any]:
        headers = self.get_headers()
        unknown_cols = [col for col in row_data if col not in headers]
        if unknown_cols:
            raise ValueError(
                f"Unknown column(s): {unknown_cols}. Valid columns are: {headers}"
            )

        ordered_values = [row_data.get(col, "") for col in headers]
        self._worksheet.append_row(ordered_values, value_input_option="USER_ENTERED")
        return dict(zip(headers, ordered_values))

    def update_cell(
        self, row_number: int, column_name: str, new_value: Any
    ) -> dict[str, Any]:
        if row_number < FIRST_DATA_ROW_INDEX:
            raise ValueError(
                f"Invalid row_number={row_number}. Must be >= {FIRST_DATA_ROW_INDEX} (row 1 is headers)."
            )

        headers = self.get_headers()
        if column_name not in headers:
            raise ValueError(
                f"Unknown column '{column_name}'. Valid columns are: {headers}"
            )

        col_index = headers.index(column_name) + 1
        self._worksheet.update_cell(row_number, col_index, new_value)
        return {
            "row_number": row_number,
            "column_name": column_name,
            "new_value": new_value,
        }


# ---------------------------------------------------------------------------
# 4. Thin Agent Tools (Self-Correcting Error Handling)
# ---------------------------------------------------------------------------

def build_sheet_tools(repo: SheetRepository) -> list[Any]:
    """Creates LangChain tools bound to an injected SheetRepository."""

    @tool
    def read_sheet_rows(filter_column: str = "", filter_value: str = "") -> str:
        """
        Read rows from the Google Sheet. Each returned item includes 'row_number'.
        Optionally filter rows by matching 'filter_column' and 'filter_value' (case-insensitive).
        Always call this before updating a row so you know the exact 'row_number' and column names.
        """
        try:
            headers = repo.get_headers()
            rows = repo.read_all_rows()
            if filter_column and filter_value:
                needle = filter_value.strip().lower()
                rows = [
                    row for row in rows
                    if str(row.get(filter_column, "")).strip().lower() == needle
                ]
            return json.dumps(
                {"headers": headers, "count": len(rows), "rows": rows},
                ensure_ascii=False,
            )
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @tool
    def add_sheet_row(row_data: dict[str, Any]) -> str:
        """
        Append a new row to the bottom of the Google Sheet.
        Pass 'row_data' as a dictionary mapping exact column headers to values,
        e.g., {"Customer": "Sara", "Product": "Laptop", "Amount": 1500, "Status": "Pending"}.
        """
        try:
            added = repo.append_row(row_data)
            return json.dumps({"status": "added", "row": added}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @tool
    def update_sheet_cell(row_number: int, column_name: str, new_value: str) -> str:
        """
        Update a single cell in the Google Sheet using its exact 1-based 'row_number'
        (from read_sheet_rows) and exact 'column_name'.
        """
        try:
            updated = repo.update_cell(
                row_number=row_number,
                column_name=column_name,
                new_value=new_value,
            )
            return json.dumps({"status": "updated", "change": updated}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    return [read_sheet_rows, add_sheet_row, update_sheet_cell]


# ---------------------------------------------------------------------------
# 5. Agent Factory & Interactive CLI
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a precise Google Sheets Assistant.
Follow these strict rules:
1. Always call `read_sheet_rows` first before answering questions, adding rows (to check column names), or updating cells (to get the exact `row_number`).
2. Never guess a `row_number` or column name.
3. If multiple rows match a user's update request, list them and ask the user which `row_number` to update instead of guessing.
4. Report exact values returned by the tools without inventing data."""


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        return "\n".join(parts).strip()
    return str(content)


def build_sheets_agent(config: AppConfig) -> Any:
    repo = GSpreadSheetRepository(
        service_account_file=config.service_account_file,
        spreadsheet_id=config.spreadsheet_id,
        sheet_name=config.sheet_name,
    )
    llm = init_chat_model(
        model=config.model_name,
        model_provider="google_genai",
        api_key=config.gemini_api_key,
        max_retries=3,
    )
    return create_agent(
        model=llm,
        tools=build_sheet_tools(repo),
        system_prompt=SYSTEM_PROMPT,
    )


def main() -> None:
    config = AppConfig.from_env()
    agent = build_sheets_agent(config)
    conversation: list[dict[str, Any]] = []

    print("Google Sheets Agent ready! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ").strip()
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            break

        conversation.append({"role": "user", "content": user_input})
        result = agent.invoke({"messages": conversation})
        conversation = result["messages"]
        print(f"\nAgent: {_extract_text(conversation[-1].content)}\n")


if __name__ == "__main__":
    main()
