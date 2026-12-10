"""Customer-service FAQ endpoint filtered by category."""
from typing import Literal

from fastapi import APIRouter, Depends, Query

from ecomshield.db.models import User
from ecomshield.routers.auth import get_current_user
from ecomshield.schemas import FaqItem, FaqResponse

router = APIRouter(prefix="/faq", tags=["faq"])

FaqCategory = Literal["entrega", "reembolso", "pagamento", "pedido", "conta"]

FAQ_BY_CATEGORY: dict[str, list[dict[str, str]]] = {
    "entrega": [
        {
            "category": "entrega",
            "question": "Qual é o prazo padrão de entrega?",
            "answer": "O prazo padrão varia de 3 a 10 dias úteis após a confirmação do pagamento, conforme o CEP.",
        },
        {
            "category": "entrega",
            "question": "Como acompanho um pedido em transporte?",
            "answer": "Informe a referência do pedido (ex.: PED-001) para consultar o status atualizado.",
        },
    ],
    "reembolso": [
        {
            "category": "reembolso",
            "question": "Qual o prazo para solicitar reembolso?",
            "answer": "Você pode solicitar devolução ou reembolso em até 7 dias corridos após o recebimento (art. 49 do CDC) ou em caso de defeito.",
        },
        {
            "category": "reembolso",
            "question": "Em quanto tempo o estorno é processado?",
            "answer": "Após aprovação, o estorno ocorre em até 5 dias úteis no Pix ou em até 2 faturas no cartão.",
        },
    ],
    "pagamento": [
        {
            "category": "pagamento",
            "question": "Quais formas de pagamento são aceitas?",
            "answer": "Aceitamos cartão de crédito, Pix e boleto bancário.",
        },
    ],
    "pedido": [
        {
            "category": "pedido",
            "question": "Posso alterar o endereço após criar o pedido?",
            "answer": "Alterações de endereço só são possíveis enquanto o pedido estiver com status 'created', antes da postagem.",
        },
    ],
    "conta": [
        {
            "category": "conta",
            "question": "Como protejo o acesso à minha conta?",
            "answer": "Utilize senha com pelo menos 12 caracteres e nunca compartilhe seu token de autenticação.",
        },
    ],
}


@router.get("", response_model=FaqResponse)
def get_faq(
    category: FaqCategory = Query(..., description="Categoria de atendimento para consulta"),
    _: User = Depends(get_current_user),
) -> FaqResponse:
    """Return authenticated customer-service FAQ entries for a category."""
    items = [FaqItem(**entry) for entry in FAQ_BY_CATEGORY[category]]
    return FaqResponse(category=category, items=items)
