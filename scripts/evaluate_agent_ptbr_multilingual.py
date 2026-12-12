"""Compare um LLM multilíngue com resultados exploratórios já registrados.

As mensagens de entrada são fictícias e serão enviadas à API OpenAI. Nenhum
resultado deste script, isoladamente, valida o modelo para produção.
"""
import asyncio
import json
from pathlib import Path
from typing import Literal

import joblib
from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel, create_model

ROOT = Path(__file__).resolve().parents[1]
INPUTS = [
    (ROOT / "output/tp5_atualizado/avaliacao_ptbr_exploratoria.json", "ajustado"),
    (ROOT / "output/tp5_atualizado/avaliacao_ptbr_v2.json", "baseline"),
]
OUTPUT = ROOT / "output/tp5_atualizado/avaliacao_ptbr_multilingue.json"
MODEL = "gpt-4.1-mini"


async def main():
    load_dotenv(ROOT / ".env")
    classes = tuple(str(item) for item in joblib.load(ROOT / "models/bitext_intent_tfidf_logreg.joblib").classes_)
    schema = create_model("Classificacao", intent=(Literal.__getitem__(classes), ...), __base__=BaseModel)
    client = AsyncOpenAI()
    semaphore = asyncio.Semaphore(4)
    rows = []
    for path, previous_key in INPUTS:
        for row in json.loads(path.read_text(encoding="utf-8")):
            rows.append({"amostra": path.name, "mensagem": row["text"], "esperado": row["expected"], "anterior": row[previous_key].get("intent")})

    async def classify(index, row):
        async with semaphore:
            try:
                result = await client.responses.parse(
                    model=MODEL,
                    instructions=("Classifique a intenção principal da mensagem de atendimento de e-commerce em português. "
                                  "Escolha exatamente um dos rótulos disponíveis no schema. "
                                  "Use a intenção expressa, sem inventar fatos. "
                                  "Distinga perguntas de prazo de rastreamento, status de reembolso de política, "
                                  "histórico de pedidos de alterações e item errado de item danificado."),
                    input=row["mensagem"],
                    text_format=schema,
                )
                row["multilingue"] = result.output_parsed.intent if result.output_parsed else None
            except Exception as exc:
                row["erro"] = type(exc).__name__
            print(f"{index}/{len(rows)} concluído", flush=True)

    await asyncio.gather(*(classify(index, row) for index, row in enumerate(rows, 1)))
    OUTPUT.write_text(json.dumps({"modelo": MODEL, "resultados": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name in ("anterior", "multilingue"):
        print(name, sum(row.get(name) == row["esperado"] for row in rows), "/", len(rows))
    print("Falhas:", sum("erro" in row or not row.get("multilingue") for row in rows))
    print("Resultados:", OUTPUT)


if __name__ == "__main__":
    asyncio.run(main())
