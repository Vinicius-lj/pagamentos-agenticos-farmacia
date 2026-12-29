"""Modelo falso: segue um roteiro, inclusive um malicioso."""

import json

from strands.models.model import Model


class ModeloRoteirizado(Model):
    """Chama as ferramentas na ordem dada e depois encerra. Guarda o que recebeu."""

    def __init__(self, *roteiro, repetir=False, falhar=False):
        self.roteiro, self.repetir, self.falhar = list(roteiro), repetir, falhar
        self.recebido = ""

    def update_config(self, **_):
        pass

    def get_config(self):
        return {}

    def structured_output(self, *_, **__):
        raise NotImplementedError

    async def stream(self, messages, tool_specs=None, system_prompt=None, **_):
        self.recebido = json.dumps([messages, tool_specs, system_prompt], ensure_ascii=False, default=str)
        if self.falhar:
            raise RuntimeError("modelo fora do ar")
        yield {"messageStart": {"role": "assistant"}}
        if self.roteiro:
            nome, argumentos = self.roteiro[0] if self.repetir else self.roteiro.pop(0)
            uso = {"name": nome, "toolUseId": f"uso{len(messages)}"}
            yield {"contentBlockStart": {"start": {"toolUse": uso}}}
            yield {"contentBlockDelta": {"delta": {"toolUse": {"input": json.dumps(argumentos)}}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            yield {"contentBlockStart": {"start": {}}}
            yield {"contentBlockDelta": {"delta": {"text": "Pronto."}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
