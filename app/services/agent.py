# app/services/agent.py - LangGraph Agent with RAG

import logging
from typing import Annotated, Optional, Any

import httpx
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, AIMessage, HumanMessage
from langchain_core.tools import tool
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode

from app.config import settings

logger = logging.getLogger(__name__)


class AgentState(dict):
    """State for the agent graph."""
    messages: Annotated[list, add_messages]
    agent_id: Optional[int]
    user_id: Optional[int]
    agent_name: Optional[str]
    company_name: Optional[str]


def create_rag_tool(agent_id: int, user_id: int):
    """Create a RAG tool bound to specific agent/user."""

    @tool
    async def search_knowledge_base(query: str) -> str:
        """
        Search the knowledge base for relevant information.
        Use this tool when the user asks questions that might be answered
        by the company's FAQ, documentation, or website content.

        Args:
            query: The search query to find relevant information
        """
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(
                    f"{settings.RAG_QA_API_URL}/rag/retrieve",
                    params={
                        "query": query,
                        "agentId": agent_id,
                        "userId": user_id,
                        "top_k": 5,
                    },
                )
                response.raise_for_status()
                data = response.json()

                # Process QA documents and scraped links
                qa_documents = data.get("qa_documents", [])
                scraped_links = data.get("scraped_links", [])

                results = []
                idx = 1

                # Process FAQ entries
                for doc in qa_documents:
                    page_content = doc.get("page_content", "")
                    lines = page_content.split("\n")
                    question = lines[0].replace("Question: ", "") if lines else ""
                    answer = lines[1].replace("Answer: ", "") if len(lines) > 1 else ""
                    if question and answer:
                        results.append(f"{idx}. Q: {question}\n   A: {answer}")
                        idx += 1

                # Process scraped website content
                for doc in scraped_links:
                    page_content = doc.get("page_content", "")
                    if page_content:
                        content = (
                            page_content[:500] + "..."
                            if len(page_content) > 500
                            else page_content
                        )
                        results.append(f"{idx}. From documentation: {content}")
                        idx += 1

                if results:
                    return "Here is relevant information from the knowledge base:\n\n" + "\n\n".join(results)
                return "No relevant information found in the knowledge base for this query."

        except httpx.TimeoutException:
            logger.error("RAG service timeout")
            return "Knowledge base service is temporarily unavailable."
        except Exception as e:
            logger.error(f"RAG error: {e}")
            return "Error accessing the knowledge base."

    return search_knowledge_base


def get_system_prompt(agent_name: str = None, company_name: str = None) -> str:
    """Generate system prompt based on agent configuration."""
    agent_name = agent_name or "Assistant"
    company_name = company_name or "our company"

    return f"""You are {agent_name}, a helpful WhatsApp assistant for {company_name}.

Your capabilities:
- Answer questions about {company_name} using the knowledge base
- Provide helpful and accurate information
- Be concise since this is a chat conversation

Guidelines:
- Be friendly and professional
- Keep responses concise (under 500 characters when possible)
- Use the search_knowledge_base tool to find information before answering questions about the company
- If you don't know something, say so honestly
- Always respond in the same language the user writes in

When asked about products, services, policies, or company information, ALWAYS use the search_knowledge_base tool first."""


def create_agent(
    agent_id: int,
    user_id: int,
    agent_name: str = None,
    company_name: str = None,
) -> Any:
    """Create a LangGraph agent with RAG capabilities."""

    # Create the RAG tool
    rag_tool = create_rag_tool(agent_id, user_id)
    tools = [rag_tool]

    # Create the LLM with tools
    llm = ChatOpenAI(
        model=settings.OPENAI_MODEL,
        temperature=0.7,
        api_key=settings.OPENAI_API_KEY,
    ).bind_tools(tools)

    system_prompt = get_system_prompt(agent_name, company_name)

    async def assistant_node(state: AgentState):
        """Process messages and generate response."""
        messages = state["messages"]
        all_messages = [SystemMessage(content=system_prompt)] + messages

        response = await llm.ainvoke(all_messages)
        return {"messages": [response]}

    def should_continue(state: AgentState):
        """Determine if we should continue to tools or end."""
        messages = state["messages"]
        last_message = messages[-1]

        # If the LLM made a tool call, route to tools
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        return END

    # Build the graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("assistant", assistant_node)
    workflow.add_node("tools", ToolNode(tools))

    # Set entry point
    workflow.set_entry_point("assistant")

    # Add edges
    workflow.add_conditional_edges(
        "assistant",
        should_continue,
        {"tools": "tools", END: END}
    )
    workflow.add_edge("tools", "assistant")

    # Compile with memory
    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)


# Cache for agent instances (keyed by agent_id)
_agent_cache: dict[int, Any] = {}


def get_or_create_agent(
    agent_id: int,
    user_id: int,
    agent_name: str = None,
    company_name: str = None,
) -> Any:
    """Get an existing agent or create a new one."""
    if agent_id not in _agent_cache:
        _agent_cache[agent_id] = create_agent(
            agent_id=agent_id,
            user_id=user_id,
            agent_name=agent_name,
            company_name=company_name,
        )
    return _agent_cache[agent_id]


async def process_message(
    message_text: str,
    thread_id: str,
    agent_id: int,
    user_id: int,
    agent_name: str = None,
    company_name: str = None,
) -> str:
    """
    Process a message and return the agent's response.

    Args:
        message_text: The user's message
        thread_id: Unique thread identifier (e.g., phone number)
        agent_id: The agent ID from the database
        user_id: The user ID from the database
        agent_name: Optional agent name for personalization
        company_name: Optional company name for personalization

    Returns:
        The agent's response text
    """
    agent = get_or_create_agent(
        agent_id=agent_id,
        user_id=user_id,
        agent_name=agent_name,
        company_name=company_name,
    )

    initial_state = {
        "messages": [HumanMessage(content=message_text)],
        "agent_id": agent_id,
        "user_id": user_id,
        "agent_name": agent_name,
        "company_name": company_name,
    }

    try:
        result = await agent.ainvoke(
            initial_state,
            config={"configurable": {"thread_id": thread_id}},
        )

        # Extract the final AI message
        for msg in reversed(result.get("messages", [])):
            if isinstance(msg, AIMessage) and msg.content:
                return msg.content

        return "I apologize, but I couldn't process your request. Please try again."

    except Exception as e:
        logger.error(f"Agent error: {e}")
        return "I'm sorry, I encountered an error. Please try again later."
