from __future__ import annotations
import hashlib, hmac, json, time
from dataclasses import dataclass
from .types import IntegrationError
from ..domain import GiftEvent

@dataclass(frozen=True, slots=True)
class VerifiedWebhook:
    event_type: str
    payload: dict
    timestamp: int

class TikTokWebhookVerifier:
    """Verifica assinatura oficial. Não presume que Gifts sejam um evento público."""
    def __init__(self, client_secret: str, tolerance_seconds: int=300):
        if not client_secret:raise ValueError("client_secret obrigatório")
        self.secret=client_secret.encode();self.tolerance=tolerance_seconds
    def verify(self, body: bytes, signature_header: str, now: int|None=None) -> VerifiedWebhook:
        fields={}
        for part in signature_header.split(","):
            if "=" in part:
                key,value=part.strip().split("=",1);fields[key]=value
        if "t" not in fields or "s" not in fields:raise IntegrationError("Assinatura TikTok incompleta")
        try:timestamp=int(fields["t"])
        except ValueError as exc:raise IntegrationError("Timestamp TikTok inválido") from exc
        now=int(time.time()) if now is None else now
        if abs(now-timestamp)>self.tolerance:raise IntegrationError("Webhook TikTok expirado")
        expected=hmac.new(self.secret,str(timestamp).encode()+b"."+body,hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,fields["s"]):raise IntegrationError("Assinatura TikTok inválida")
        try:data=json.loads(body)
        except json.JSONDecodeError as exc:raise IntegrationError("JSON TikTok inválido") from exc
        return VerifiedWebhook(str(data.get("event","")),data,timestamp)

class AuthorizedGiftNormalizer:
    """Converte payload de um produto LIVE autorizado quando o contrato for concedido."""
    REQUIRED=("event_id","gift_name","sender","quantity")
    def normalize(self, payload: dict) -> GiftEvent:
        missing=[key for key in self.REQUIRED if key not in payload]
        if missing:raise IntegrationError("Payload LIVE incompleto: "+", ".join(missing))
        quantity=int(payload["quantity"])
        if quantity<1:raise IntegrationError("Quantidade de Gift inválida")
        return GiftEvent(str(payload["gift_name"]),str(payload["sender"]),quantity,str(payload["event_id"]))

class AuthorizedTikTokEventSource:
    def __init__(self,client_secret:str,event_type:str="authorized.live.gift"):
        self.verifier=TikTokWebhookVerifier(client_secret);self.normalizer=AuthorizedGiftNormalizer();self.event_type=event_type;self._callbacks=[]
    def subscribe(self,callback):self._callbacks.append(callback)
    def ingest(self,body:bytes,signature_header:str,now:int|None=None)->GiftEvent:
        verified=self.verifier.verify(body,signature_header,now)
        if verified.event_type!=self.event_type:raise IntegrationError(f"Evento TikTok não autorizado para Gifts: {verified.event_type}")
        content=verified.payload.get("content",verified.payload)
        if isinstance(content,str):
            try:content=json.loads(content)
            except json.JSONDecodeError as exc:raise IntegrationError("Conteúdo TikTok inválido") from exc
        event=self.normalizer.normalize(content)
        for callback in tuple(self._callbacks):callback(event)
        return event
