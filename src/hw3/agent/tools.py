TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": (
                "Поиск по актуальной документации NimbusDesk. "
                "Используй для вопросов о правилах, лимитах и инструкциях."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_account",
            "description": (
                "Получение фактического тарифа, региона "
                "и состояния хранилища организации пользователя."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_service_status",
            "description": (
                "Получение текущего состояния сервиса "
                "в регионе организации пользователя."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "enum": ["upload", "auth", "search"],
                    },
                },
                "required": ["service_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_ticket",
            "description": "Получение состояния обращения в поддержку.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "string"},
                },
                "required": ["ticket_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": (
                "Подготавливает предложение о создании обращения. "
                "Не создаёт само обращение. "
                "Требует отдельного подтверждения пользователя. "
                "Используй только по явной просьбе пользователя."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {
                        "type": "string",
                        "enum": ["upload", "auth", "search"],
                    },
                    "subject": {"type": "string"},
                    "description": {"type": "string"},
                    "priority": {
                        "type": "string",
                        "enum": ["P1", "P2", "P3"],
                    },
                },
                "required": [
                    "service_id",
                    "subject",
                    "description",
                    "priority",
                ],
                "additionalProperties": False,
            },
        },
    },
]