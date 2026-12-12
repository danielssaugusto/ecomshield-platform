"""Retesta dois casos e contrasta intenções próximas, em dados fictícios."""
import asyncio
from pathlib import Path

import evaluate_integrated_agent_100 as evaluation

evaluation.GROUPS = {
    "track_order": ["Pode localizar a compra que fiz ontem?", "Onde encontro meu pedido recém-feito?", "Quero saber onde está a compra que fiz hoje.", "Consulte o andamento do meu pedido atual."],
    "order_history": ["Mostre a lista de compras que fiz nos últimos meses.", "Quero revisar todos os pedidos antigos da minha conta.", "Onde vejo meu histórico de pedidos?", "Preciso encontrar uma compra antiga na lista de pedidos."],
    "cancel_order": ["Preciso interromper um pedido recém-feito.", "Não vou mais querer o pedido de hoje.", "Quero cancelar a compra que acabei de fazer.", "Gostaria de desistir da encomenda antes do envio."],
    "change_order": ["Quero alterar o endereço de entrega do pedido, sem cancelar.", "Preciso mudar a quantidade no meu pedido existente.", "Troquem a cor do produto no pedido que fiz.", "Como edito os detalhes da minha compra sem desistir dela?"],
    "delivery_time": ["Quando está prevista a chegada da encomenda?", "Quanto tempo deve demorar para meu produto chegar?", "Qual é o prazo de entrega para a minha compra?", "Em que data vocês estimam entregar meu pedido?"],
}
evaluation.EXPECTED_SIZE = 20
evaluation.OUTPUT_PATH = Path("output/tp5_atualizado/avaliacao_ptbr_casos_proximos.json")

if __name__ == "__main__":
    asyncio.run(evaluation.main())
