
#### Not finished - i eventually used on the foundry model only



# Before running the sample:
#    pip install "azure-ai-projects>=2.1.0"

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from dotenv import load_dotenv
import os
from pathlib import Path
import requests


from azure.ai.projects.models import PromptAgentDefinition, MicrosoftCopilotHarness
from azure.identity import DefaultAzureCredential


# Connect to the Foundry project
load_dotenv(Path(__file__).parent / ".env")
    # The decision API uses the resource endpoint, not the project endpoint
endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
model = os.environ["MODEL_DEPLOYMENT_NAME"]
agent_name = os.environ["AGENT_NAME"]
project_client = AIProjectClient(
    endpoint=endpoint,
    credential=DefaultAzureCredential(),
    allow_preview=True,                 # needed for the Copilot harness
)

# Create the agent
agent = project_client.agents.create_version(
    agent_name=agent_name,
    definition=PromptAgentDefinition(
        model=model,
        instructions="You check whether a tortoise is flipped over. When the user describes a tortoise, call the tool llmcheck (operation check) with exactly this JSON body:\n"
        '{"model":"Decision-1.1","state":"<the user\'s description, word for word>","questions":{"on_its_back":{"type":"noul","instructions":"Is the tortoise flipped over (on its back or tipped onto its side) and unable to walk?"}}}\n'
        "Rules: always call the tool; never change the model, the question name or the question text. The result is in answers.on_its_back.noul (a probability from 0 to 1). Reply with it as a percentage. If it is above 0.9, start your reply with \"ALERT: tortoise flipped over\". If the tool returns an error, show the error exactly as received.",
        harness=MicrosoftCopilotHarness(),
           # see step 2
        # skills=[SkillReference(...)],   # optional, see step 2
    ),
)

print("Agent:", agent.name, "version", agent.version)

# --- Step 3: talk to the agent ---
openai_client = project_client.get_openai_client(agent_name=agent_name)

print("Creating conversation...")
conversation = openai_client.conversations.create()
print("Conversation:", conversation.id)

user_message = "Say hello and tell me what you can do."

print("Sending message...")
response = openai_client.responses.create(
    conversation=conversation.id,
    input=[{"role": "user", "content": user_message}],
)

# Wait in case the run is still going
while response.status in ("queued", "in_progress"):
    time.sleep(2)
    response = openai_client.responses.retrieve(response.id)

print("Status:", response.status)
print("Error:", response.error)
print("Reply:", response.output_text)