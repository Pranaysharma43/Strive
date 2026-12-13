"""OpenAPI hook: documents the response envelope and common errors for every endpoint."""

NULL = {"nullable": True, "example": None}


def _envelope_schema(success, code, message, data, errors):
    return {
        "type": "object",
        "required": ["success", "code", "message", "data", "errors"],
        "properties": {
            "success": {"type": "boolean", "example": success},
            "code": {"type": "string", "description": "Stable machine-readable code", "example": code},
            "message": {"type": "string", "example": message},
            "data": data,
            "errors": errors,
        },
    }


ERROR_SCHEMA = _envelope_schema(
    False,
    "validation_error",
    "Please check the submitted data.",
    NULL,
    {
        "type": "object",
        "nullable": True,
        "description": "Messages per field; only set for validation_error",
        "additionalProperties": {"type": "array", "items": {"type": "string"}},
        "example": {"mobile": ["This field is required."]},
    },
)


def wrap_responses(result, generator, request, public):
    result.setdefault("components", {}).setdefault("schemas", {})["Error"] = ERROR_SCHEMA
    error_content = {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}

    for operations in result["paths"].values():
        for operation in operations.values():
            responses = operation["responses"]
            if "requestBody" in operation:
                responses.setdefault("400", {"description": "`validation_error`"})
            if operation.get("security") and {} not in operation["security"]:
                responses.setdefault("401", {"description": "`not_authenticated` or `token_not_valid`"})

            for status, response in responses.items():
                if status[0] in "45":
                    response["content"] = error_content
                elif status != "204":
                    data = response.get("content", {}).get("application/json", {}).get("schema", NULL)
                    schema = _envelope_schema(True, "ok", "Success.", data, NULL)
                    response["content"] = {"application/json": {"schema": schema}}
    return result
