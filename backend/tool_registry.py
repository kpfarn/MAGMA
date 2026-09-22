tools = {}

def register_tool(name, description, function):
    tools[name] = {
        "description": description,
        "function": function
    }

def run_tool(name, **kwargs):
    result = tools[name]["function"](**kwargs)
    return {"result": result}