"""Compara a nova orientação com a versão anterior em frases adicionais."""
import asyncio
import os

import evaluate_agent_ptbr_smoke as evaluation

evaluation.CASES = [
    ("Meu pacote tinha uma camiseta azul mas eu pedi vermelha.", "wrong_item"),
    ("A encomenda trouxe um objeto que não era o comprado.", "wrong_item"),
    ("O modelo que recebi não corresponde ao meu pedido.", "wrong_item"),
    ("Existe estoque desse produto no site?", "availability_online"),
    ("Posso comprar este item pela loja virtual agora?", "availability_online"),
    ("Esse produto está à venda pela internet?", "availability_online"),
    ("Quantos dias levará até meu pacote chegar?", "delivery_time"),
    ("Qual é a data estimada da minha entrega?", "delivery_time"),
    ("Quando devo receber a mercadoria comprada?", "delivery_time"),
    ("Quero rever uma lista de todas as compras feitas na conta.", "order_history"),
    ("Como consulto o histórico de pedidos anteriores?", "order_history"),
    ("Onde estão registradas minhas compras passadas?", "order_history"),
    ("Como faço para acompanhar a localização da minha entrega?", "track_delivery"),
    ("Em que etapa está o dinheiro que pedi de volta?", "refund_status"),
    ("Aceitam pagamento por cartão de crédito?", "payment_methods"),
    ("O pedido não será mais necessário, quero cancelá-lo.", "cancel_order"),
    ("Preciso conversar com uma pessoa do suporte.", "human_agent"),
    ("Não consigo acessar minha conta porque esqueci a senha.", "recover_password"),
    ("A mercadoria chegou danificada na caixa.", "damaged_delivery"),
    ("Pode informar o custo da entrega para o meu CEP?", "shipping_costs"),
]
evaluation.ADDED_GUIDANCE = '''Ao traduzir, use vocabulário típico de atendimento: "wrong product" ou
"wrong item" para o produto errado recebido; "product availability online"
para disponibilidade na loja online; "delivery time" ou "delivery date"
para prazo; "order history" ou "purchase history" para compras anteriores.
Mantenha o sentido e os detalhes do cliente, sem inventar ações.
'''
evaluation.EXCLUDE_GUIDANCE = ""
evaluation.APPEND_GUIDANCE = evaluation.ADDED_GUIDANCE
os.environ["ECOMSHIELD_EVAL_OUTPUT"] = "output/tp5_atualizado/avaliacao_ptbr_v2.json"

if __name__ == "__main__":
    asyncio.run(evaluation.main())
