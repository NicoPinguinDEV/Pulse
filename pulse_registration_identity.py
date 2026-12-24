"""Preserve public endpoint identities when splitting registration functions."""


def preserve_endpoint_names(functions, module_name, registration_name="register"):
    for function in functions:
        function.__module__ = module_name
        function.__qualname__ = f"{registration_name}.<locals>.{function.__name__}"
