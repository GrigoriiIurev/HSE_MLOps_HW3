from hw3.telemetry import traced, set_attributes

from contextlib import aclosing
from time import perf_counter
from types import SimpleNamespace

from hw3.agent.llm import generate_stream


@traced("llm.stream")
async def collect_stream(messages, tools, emit):
    content = []
    tool_calls = {}

    input_tokens = 0
    output_tokens = 0

    finish_reason = None
    ttft = None

    started = perf_counter()

    async with aclosing(generate_stream(messages, tools)) as stream:
        async for chunk in stream:
            if chunk.usage is not None:
                input_tokens = chunk.usage.prompt_tokens
                output_tokens = chunk.usage.completion_tokens

            if ttft is None and chunk.choices:
                ttft = perf_counter() - started
                set_attributes({"llm.ttft": ttft})

            if not chunk.choices:
                continue

            choice = chunk.choices[0]
            delta = choice.delta

            if choice.finish_reason is not None:
                finish_reason = choice.finish_reason

            if delta.content:
                if ttft is None:
                    ttft = perf_counter() - started

                content.append(delta.content)

                await emit(
                    "delta",
                    {"content": delta.content},
                )

            for call in delta.tool_calls or []:
                current = tool_calls.setdefault(
                    call.index,
                    {
                        "id": "",
                        "type": "function",
                        "function": {
                            "name": "",
                            "arguments": "",
                        },
                    },
                )

                if call.id:
                    current["id"] += call.id

                if call.function is not None:
                    if call.function.name:
                        current["function"]["name"] += call.function.name

                    if call.function.arguments:
                        current["function"]["arguments"] += call.function.arguments

    set_attributes(
        {
            "llm.finish_reason": finish_reason or "unknown",
            "llm.latency": perf_counter() - started,
        }
    )

    return {
        "content": "".join(content),
        "tool_calls": [tool_calls[index] for index in sorted(tool_calls)],
        "finish_reason": finish_reason,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "ttft": ttft,
        "latency": perf_counter() - started,
    }


class StreamMessage:
    def __init__(self, content, tool_calls):
        self.content = content
        self.raw_tool_calls = tool_calls

        self.tool_calls = [
            SimpleNamespace(
                id=call["id"],
                function=SimpleNamespace(**call["function"]),
            )
            for call in tool_calls
        ]

    def model_dump(self, exclude_none=True):
        message = {
            "role": "assistant",
            "content": self.content,
        }

        if self.raw_tool_calls:
            message["tool_calls"] = self.raw_tool_calls

        return message


async def generate_stream_response(
    messages,
    tools,
    emit,
):
    result = await collect_stream(
        messages,
        tools,
        emit,
    )

    message = StreamMessage(
        result["content"],
        result["tool_calls"],
    )

    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=message,
                finish_reason=result["finish_reason"],
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=result["input_tokens"],
            completion_tokens=result["output_tokens"],
        ),
    )
