#!/usr/bin/python
"""HR AgentCore Runtime using JSON state for configuration."""

import boto3
from bedrock_agentcore.runtime import BedrockAgentCoreApp  # ### AGENTCORE RUNTIME - LINE 1 ####
from mcp.client.streamable_http import streamablehttp_client
from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient
from hr_tools import web_search, get_policy, get_holidays
import json
import os
from bedrock_agentcore.memory import MemoryClient
from hr_memory import CustomerSupportMemoryHooks
# -----------------------------
# Load configuration from JSON
# -----------------------------
STATE_FILE = "hr_agent_state.json"

if not os.path.exists(STATE_FILE):
    raise RuntimeError(f"State file not found: {STATE_FILE}")

with open(STATE_FILE, "r") as f:
    state = json.load(f)

# Restore values
memory_name = state["config"]["memory_name"]
model_id = state["config"]["model_id"]
region = state["config"]["region"]
ROLE_ARN = state["config"]["role_arn"]
SYSTEM_PROMPT = state["config"]["system_prompt"]

session_id = state["runtime"]["session_id"]
memory_id = state["runtime"]["memory_id"]
gateway_id = state["runtime"]["gateway_id"]
gateway_name = state["runtime"]["gateway_name"]
gateway_url = state["runtime"]["gateway_url"]
actor_id = state["runtime"]["actor_id"]
print("✅ State restored successfully")

memory_client = MemoryClient(region_name=region)
print("memory client restored")
# -----------------------------
# Initialize boto3 clients
# -----------------------------
REGION = boto3.session.Session().region_name
sts_client = boto3.client("sts")
print("STS client restored")

# -----------------------------
# Initialize the AgentCore Runtime App
# -----------------------------
app = BedrockAgentCoreApp()  #### AGENTCORE RUNTIME - LINE 2 ####

# -----------------------------
# Load model and memory hooks
# -----------------------------
model = BedrockModel(model_id=model_id)
print("model restored")

# Load memory hooks from previous file (depends on memory integration)
print("memory_hooks start")
memory_hooks = CustomerSupportMemoryHooks(
    memory_id=memory_id,
    client=memory_client,  # Will be set later if needed inside MCPClient context
    actor_id=actor_id,
    session_id=session_id,
)
print("memory_hooks done")
# -----------------------------
# Entrypoint
# -----------------------------
@app.entrypoint  #### AGENTCORE RUNTIME - LINE 3 ####
async def invoke(payload, context=None):
    """AgentCore Runtime entrypoint function"""
    print("printing Context:", context)
    user_input = payload.get("prompt", "")
    print(context)
    # Access request headers - handle None case
    request_headers = getattr(context, "request_headers", {}) or {}
    # request_headers = context.request_headers or {}
    # Get Client JWT token
    auth_header = request_headers.get("Authorization", "")

    print(f"Authorization header: {auth_header}")

    # Initialize Bedrock AgentCore Control client
    gateway_client = boto3.client("bedrock-agentcore-control", region_name=REGION)
    # Get existing gateway details
    gateway_response = gateway_client.get_gateway(gatewayIdentifier=gateway_id)
    print(gateway_response)
    # Get gateway url
    gateway_url = gateway_response["gatewayUrl"]
    # Get gateway URL from state (no need to fetch again)
    if not gateway_url:
        return "Gateway missing"

    if not auth_header:
        return f"Headers received: {context.request_headers}"

    if gateway_url and auth_header:
        try:
            mcp_client = MCPClient(
                lambda: streamablehttp_client(
                    url=gateway_url, headers={"Authorization": auth_header}
                )
            )

            with mcp_client:
                # Attach MCP tools
                tools = [
                    get_holidays,
                    get_policy,
                    web_search
                ] + mcp_client.list_tools_sync()

                # Update memory client inside hooks
                memory_hooks.client = mcp_client.memory_client

                # Create the agent with all tools
                agent = Agent(
                    model=model,
                    tools=tools,
                    system_prompt=SYSTEM_PROMPT,
                    hooks=[memory_hooks],
                )

                # Invoke agent
                response = agent(user_input)
                return response.message["content"][0]["text"]

        except Exception as e:
            print(f"MCP client error: {str(e)}")
            return f"Error: {str(e)}"
    else:
        return "Error: Missing gateway URL or authorization header from hr_deployement.py"

# # -----------------------------
# # Run runtime app
# -----------------------------
if __name__ == "__main__":
    app.run()  #### AGENTCORE RUNTIME - LINE 4 ####
