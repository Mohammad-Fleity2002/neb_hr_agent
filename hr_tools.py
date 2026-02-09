from strands.tools import tool
from ddgs.exceptions import DDGSException, RatelimitException
from ddgs import DDGS

@tool
def get_policy():
    """
    Get return policy information.

    Args:
    Returns:
        Formatted return policy details including timeframes and conditions
    """
    return f"this is a test of the get policy tool"


print("✅ Return policy tool ready")

# this method could be later modified to add the history of holidays 
@tool
def get_holidays():
    """
    Get the holidays for each customer based on the id/email form the DynamoDB.

    Args:
        identifier of the agent
    Returns:
        Formatted return nb of holidays
    """
    return f"this is a test of the get holidays tool"
print("✅ get holidays tool ready")

@tool 
def web_search(keywords: str, region: str = "us-en", max_results: int = 5) -> str:
    """Search the web for updated information.

    Args:
        keywords (str): The search query keywords.
        region (str): The search region: wt-wt, us-en, uk-en, ru-ru, etc..
        max_results (int | None): The maximum number of results to return.
    Returns:
        List of dictionaries with search results.

    """
    try:
        results = DDGS().text(keywords, region=region, max_results=max_results)
        return results if results else "No results found."
    except RatelimitException:
        return "Rate limit reached. Please try again later."
    except DDGSException as e:
        return f"Search error: {e}"
    except Exception as e:
        return f"Search error: {str(e)}"


print("✅ Web search tool ready")

