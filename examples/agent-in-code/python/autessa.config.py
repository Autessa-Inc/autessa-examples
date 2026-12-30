"""A bike shop's repair desk agent, in code: one agent, the tool it calls, and its firewall.

    autessa-cdk test                   run tests/ offline (the model is stubbed)
    autessa-cdk chat RepairDesk        talk to it here, on Autessa's models (tools run on your machine)
    autessa-cdk diff --stage dev       see what a deploy would change
    autessa-cdk deploy --stage dev
"""
from autessa.cdk import Agent, Project, Tool

project = Project("repair-desk")

lookup_repair = Tool(
    project,
    "LookupRepair",
    source="tools/lookup-repair.as",
    description="Look up a bike repair ticket by its id. Returns its status, the bike and the day it is ready.",
    inputs={
        "type": "object",
        "properties": {"ticketId": {"type": "string", "description": "The repair ticket id, for example R1001"}},
        "required": ["ticketId"],
    },
)

Agent(
    project,
    "RepairDesk",
    instructions="You answer questions about bike repairs. Look the ticket up before you answer, keep replies to "
    "one or two sentences, and never read out payment details.",
    model="small",
    tools=[lookup_repair],
    # The agent's own firewall config: stop prompt injection, and stop the step when a check can't run.
    firewall={"ifACheckCantRun": "BLOCK", "userInputs": {"promptInjection": "BLOCK"}},
)
