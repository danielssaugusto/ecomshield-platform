"""Registra demonstração real do agente com dados fictícios e API local.

As mensagens são enviadas à API OpenAI e geram custos. Use exclusivamente
ECOMSHIELD_API_URL local com banco descartável. Nunca registre tokens ou chaves.
"""
import argparse
import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv


async def worker(mode, message, session_path, conversation):
    from agents import Runner, set_tracing_disabled

    set_tracing_disabled(True)
    spec = importlib.util.spec_from_file_location("agent_demo_real", "agents/customer_service_agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = await Runner.run(module.choose_agent(mode), message, session=module.make_session(conversation, Path(session_path)))
    outputs = []
    for item in result.new_items:
        if getattr(item, "type", "") == "tool_call_output_item":
            raw = item.raw_item
            outputs.append(raw.get("output") if isinstance(raw, dict) else getattr(raw, "output", None))
    print(json.dumps({"modo": mode, "mensagem": message, "ferramentas": module._extract_called_tools(result), "rodadas_runner": len(result.raw_responses), "saidas_ferramentas": outputs, "resposta": result.final_output}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--mode")
    parser.add_argument("--message")
    parser.add_argument("--session")
    parser.add_argument("--conversation", default="demo-integrada")
    args = parser.parse_args()
    load_dotenv()
    if args.worker:
        asyncio.run(worker(args.mode, args.message, args.session, args.conversation))
        return
    url = os.environ["ECOMSHIELD_API_URL"].rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Use API local com banco descartável")
    response = requests.post(url + "/auth/register", json={"username": "demo_integrada", "email": "demo.integrada@example.com", "password": "TesteLocal123!"}, timeout=10)
    response.raise_for_status()
    response = requests.post(url + "/auth/token", data={"username": "demo_integrada", "password": "TesteLocal123!"}, timeout=10)
    response.raise_for_status()
    environment = os.environ.copy()
    environment["ECOMSHIELD_API_TOKEN"] = response.json()["access_token"]
    cases = [
        ("default", "Meu nome é Lúcia. Meu pedido ainda não chegou. Lembre meu nome para a próxima mensagem.", "memoria"),
        ("force-classify", "Qual é meu nome? Meu pedido ainda não chegou.", "memoria"),
        ("default", "Olá!", "padrao"),
        ("stop-first", "Olá!", "parada"),
        ("classify-once", "Quero solicitar reembolso da compra.", "classificacao"),
        ("force-classify", "Quero solicitar reembolso da compra.", "forcado"),
    ]
    rows = []
    with tempfile.TemporaryDirectory(prefix="ecomshield-demonstracao-") as directory:
        session_path = str(Path(directory) / "memory.sqlite3")
        for index, (mode, message, conversation) in enumerate(cases, 1):
            command = [sys.executable, __file__, "--worker", "--mode", mode, "--message", message, "--session", session_path, "--conversation", conversation]
            result = subprocess.run(command, env=environment, text=True, capture_output=True, check=True)
            rows.append(json.loads(result.stdout.strip()))
            print(f"{index}/{len(cases)} cenários concluídos", flush=True)
    output = Path("output/tp5_atualizado/demonstracao_integrada_agente.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"descricao": "Demonstração real com dados fictícios e processos separados", "cenarios": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Evidência:", output)


if __name__ == "__main__":
    main()
