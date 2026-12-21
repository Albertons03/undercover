"""Run an isolated, network-guarded backend for browser tests."""

import os
from itertools import repeat
from pathlib import Path

import pytest
import uvicorn
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import main as agent
from agent.tests.network_guard import install_network_guard
from backend.seed import seed


class BrowserStubModel(GenericFakeChatModel):
    """Provide deterministic structured responses without a provider."""

    def bind_tools(self, tools, **kwargs):
        return self


def stub_model() -> BrowserStubModel:
    """Return a model that refers claims without making a network request."""
    reply = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "Decision",
                "args": {
                    "outcome": "refer",
                    "payout_cents": 0,
                    "calculation": None,
                    "reason": "The claim needs review.",
                    "explanation": (
                        "The claim needs review. The policy sets out the requirements."
                    ),
                    "policy_sections": ["11"],
                },
                "id": "browser-decision",
            }
        ],
    )
    return BrowserStubModel(messages=repeat(reply))


def main() -> None:
    """Start the test backend with an isolated database."""
    database = Path(os.environ["UNDERCOVER_E2E_DB"])
    database.touch(exist_ok=False)
    with pytest.MonkeyPatch.context() as patch:
        os.environ["UNDERCOVER_DB_PATH"] = str(database)
        seed()
        install_network_guard(patch)
        patch.setattr(agent, "model", stub_model)
        uvicorn.run("backend.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
