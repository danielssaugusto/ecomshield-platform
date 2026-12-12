"""Verifica o frontend quando a documentação pública está desativada."""
import shutil
import subprocess
from pathlib import Path

import pytest


def test_frontend_forms_and_health_without_public_openapi():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js necessário para executar o JavaScript do frontend")
    html = Path("frontend/index.html").read_text(encoding="utf-8")
    script = html.split("<script>", 1)[1].split("</script>", 1)[0]
    script = script.replace("boot().then(()=>{if(S.me)load()});", "")
    harness = r"""
globalThis.localStorage = {getItem: () => null};
globalThis.sessionStorage = {getItem: () => null};
globalThis.window = {location: {origin: 'http://localhost'}};
globalThis.location = {protocol: 'http:'};
globalThis.fetch = async url => ({status: url.endsWith('/health') ? 200 : 404,
  ok: url.endsWith('/health'), headers: {get: () => null},
  text: async () => url.endsWith('/health') ? '{}' : '{"detail":"Not Found"}'});
""" + script + r"""
render = () => {};
(async () => {
 await boot();
 if (!S.up || S.spec !== null) throw new Error('Estado incorreto sem OpenAPI');
 const review = bodySchema('/reviews/', 'post');
 const refund = bodySchema('/refunds/', 'post');
 const update = bodySchema('/refunds/{refund_id}', 'patch');
 if (!fields(review).includes('name="product_name"') ||
     !fields(review).includes('name="review_text"') ||
     !fields(refund).includes('name="amount"') ||
     !fields(update).includes('value="approved"') ||
     !pathOp('/predictions/predict', 'post')) throw new Error('Formulários indisponíveis');
 if (cell('product_name', '<script>alert(1)</script>').includes('<script>'))
   throw new Error('Texto da avaliação não foi escapado');
})().catch(e => {console.error(e); process.exitCode = 1});
"""
    subprocess.run([node, "-e", harness], check=True, capture_output=True, text=True)
