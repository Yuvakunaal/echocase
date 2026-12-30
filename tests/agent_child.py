"""Helper for the kill-and-resume test: runs the agents in its own process."""

import json
import os

from echocase_agents.diary import PostgresDiary
from echocase_agents.model import FakeModel
from echocase_agents.workflow import investigate_case, postgres_saver

from tests.test_agents import INVESTIGATION, LESSON, POLICY, URL
from tests.test_policy_p03 import priya


class Killed(FakeModel):
    def generate(self, role, prompt, schema):
        if role == "learning_agent":
            os._exit(42)
        return super().generate(role, prompt, schema)


def main(run_id: str, mode: str) -> None:
    import psycopg

    replies = {"investigator": [INVESTIGATION], "policy_analyst": [POLICY],
               "learning_agent": [LESSON]}
    model = (Killed if mode == "crash" else FakeModel)(replies)
    with psycopg.connect(URL) as connection, postgres_saver(URL) as saver:
        result = investigate_case(priya(), "made-up ticket", model, PostgresDiary(connection),
                                  saver, case_id="case-1", run_id=run_id)
    print(json.dumps({"status": result["status"], "called": model.roles_called()}))
