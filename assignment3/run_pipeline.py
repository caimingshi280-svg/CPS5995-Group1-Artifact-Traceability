# -*- coding: utf-8 -*-
"""One-click pipeline: Requirements Agent -> channel -> Modelling Agent."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import INTER_AGENT_LOG, LOGS, log
from modelling_agent.agent import ModellingAgent
from requirements_agent.agent import RequirementsAgent


def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    # fresh log for this run
    INTER_AGENT_LOG.write_text("", encoding="utf-8")
    log("pipeline", "==== Assignment 3 multi-agent run start ====")
    msg = RequirementsAgent().run()
    log("pipeline", f"channel hand-off complete: {msg.name}")
    results = ModellingAgent().run()
    log("pipeline", f"diagrams: {results}")
    log("pipeline", "==== Assignment 3 multi-agent run end ====")
    print("\nOutputs:")
    for k, v in results.items():
        print(f"  {k}: {v}")
    print(f"Log: {INTER_AGENT_LOG}")


if __name__ == "__main__":
    main()
