#!/usr/bin/python
"""AgentCore Memory integration for Strands agents."""

import logging
import uuid
import json
import os

import boto3
from bedrock_agentcore.memory import MemoryClient
from bedrock_agentcore.memory.constants import StrategyType
from boto3.session import Session
from strands.hooks import (
    AfterInvocationEvent,
    HookProvider,
    HookRegistry,
    MessageAddedEvent,
)

# -----------------------------
# Load state from JSON file
# -----------------------------
STATE_FILE = "hr_agent_state.json"

if not os.path.exists(STATE_FILE):
    raise RuntimeError(f"State file not found: {STATE_FILE}")

with open(STATE_FILE, "r") as f:
    state = json.load(f)

REGION = state["config"]["region"]
MEMORY_ID = state["runtime"]["memory_id"]
SESSION_ID = state["runtime"]["session_id"]

# Actor remains logical (not infra-generated)
# ACTOR_ID = state["runtime"].get("actor_id", "employee_001")
# ACTOR_ID = "customer_001"
actor_id = state["runtime"]["actor_id"]
ACTOR_ID=actor_id

# -----------------------------
# Initialization
# -----------------------------
logger = logging.getLogger(__name__)

boto_session = Session(region_name=REGION)
memory_client = MemoryClient(region_name=REGION)

memory_name = "CustomerSupportMemory"  # unchanged (logical name)

# -----------------------------
# Memory getter (no SSM)
# -----------------------------
def create_or_get_memory_resource():
    """
    Memory is assumed to already exist.
    This function now ONLY validates it.
    """
    try:
        memory_client.gmcp_client.get_memory(memoryId=MEMORY_ID)
        return MEMORY_ID
    except Exception as e:
        raise RuntimeError(
            "Memory ID from state file is invalid or deleted"
        ) from e


# -----------------------------
# Memory deletion (no SSM)
# -----------------------------
def delete_memory(memory_hook):
    try:
        memory_client.delete_memory(memory_id=memory_hook.memory_id)
    except Exception:
        pass


# -----------------------------
# Hooks (unchanged logic)
# -----------------------------
class CustomerSupportMemoryHooks(HookProvider):
    """Memory hooks for customer support agent"""

    def __init__(
        self, memory_id: str, client: MemoryClient, actor_id: str, session_id: str
    ):
        self.memory_id = memory_id
        self.client = client
        self.actor_id = actor_id
        self.session_id = session_id
        self.namespaces = {
            i["type"]: i["namespaces"][0]
            for i in self.client.get_memory_strategies(self.memory_id)
        }

    def retrieve_customer_context(self, event: MessageAddedEvent):
        """Retrieve customer context before processing support query"""
        messages = event.agent.messages
        if (
            messages[-1]["role"] == "user"
            and "toolResult" not in messages[-1]["content"][0]
        ):
            user_query = messages[-1]["content"][0]["text"]

            try:
                all_context = []

                for context_type, namespace in self.namespaces.items():
                    memories = self.client.retrieve_memories(
                        memory_id=self.memory_id,
                        namespace=namespace.format(actorId=self.actor_id),
                        query=user_query,
                        top_k=3,
                    )

                    for memory in memories:
                        if isinstance(memory, dict):
                            content = memory.get("content", {})
                            if isinstance(content, dict):
                                text = content.get("text", "").strip()
                                if text:
                                    all_context.append(
                                        f"[{context_type.upper()}] {text}"
                                    )

                if all_context:
                    context_text = "\n".join(all_context)
                    original_text = messages[-1]["content"][0]["text"]
                    messages[-1]["content"][0]["text"] = (
                        f"Customer Context:\n{context_text}\n\n{original_text}"
                    )
                    logger.info(f"Retrieved {len(all_context)} customer context items")

            except Exception as e:
                logger.error(f"Failed to retrieve customer context: {e}")

    def save_support_interaction(self, event: AfterInvocationEvent):
        """Save customer support interaction after agent response"""
        try:
            messages = event.agent.messages
            if len(messages) >= 2 and messages[-1]["role"] == "assistant":
                customer_query = None
                agent_response = None

                for msg in reversed(messages):
                    if msg["role"] == "assistant" and not agent_response:
                        agent_response = msg["content"][0]["text"]
                    elif (
                        msg["role"] == "user"
                        and not customer_query
                        and "toolResult" not in msg["content"][0]
                    ):
                        customer_query = msg["content"][0]["text"]
                        break

                if customer_query and agent_response:
                    self.client.create_event(
                        memory_id=self.memory_id,
                        actor_id=self.actor_id,
                        session_id=self.session_id,
                        messages=[
                            (customer_query, "USER"),
                            (agent_response, "ASSISTANT"),
                        ],
                    )
                    logger.info("Saved support interaction to memory")

        except Exception as e:
            logger.error(f"Failed to save support interaction: {e}")

    def register_hooks(self, registry: HookRegistry) -> None:
        registry.add_callback(MessageAddedEvent, self.retrieve_customer_context)
        registry.add_callback(AfterInvocationEvent, self.save_support_interaction)
        logger.info("Customer support memory hooks registered")
