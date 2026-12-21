"""Provider adapters: fetch official sources, normalize to CatalogItem, plan guarded syncs."""

from .arvancloud import ArvanCloudAdapter
from .asiatech import AsiatechAdapter
from .aviato import AviatoAdapter
from .base import (
    AdapterHealth,
    InventoryConnector,
    ParseError,
    ProviderAdapter,
    RawCatalog,
    SourceBlockedError,
    natural_key,
)
from .chabokan import ChabokanAdapter
from .feed import FeedAdapter, FeedError, build_feed, feed_info, generate_signing_key, read_feed, sign_feed
from .ferdowsi import FerdowsiAdapter
from .hostiran import HostIranAdapter
from .iranserver import IranServerAdapter
from .liara import LiaraAdapter
from .mahancloud import MahanCloudAdapter
from .manual import ManualPriceAdapter
from .mobinhost import MobinHostAdapter
from .paasta import PaastaAdapter
from .parspack import ParsPackAdapter
from .sepehrsabz import SepehrSabzAdapter
from .serverir import ServerIrAdapter
from .sync import SyncPlan, plan_sync
from .trusthost import TrustHostAdapter

#: Adapters with live parsers. Abrha publishes only a starting price, so its seed snapshot stays discovery-only
#: and syncs report 'not_implemented'.
ADAPTERS: dict[str, type] = {
    "arvancloud": ArvanCloudAdapter,
    "liara": LiaraAdapter,
    "serverir": ServerIrAdapter,
    "iranserver": IranServerAdapter,
    "chabokan": ChabokanAdapter,
    "mobinhost": MobinHostAdapter,
    "parspack": ParsPackAdapter,
    "hostiran": HostIranAdapter,
    "trusthost": TrustHostAdapter,
    "aviato": AviatoAdapter,
    "mahancloud": MahanCloudAdapter,
    "asiatech": AsiatechAdapter,
    "ferdowsi": FerdowsiAdapter,
    "paasta": PaastaAdapter,
    "sepehrsabz": SepehrSabzAdapter,
}

SECOND_WAVE_STATUS = {
    "abrha": "Only a starting price is public; needs an authenticated/full source.",
}


def get_adapter(provider_id: str):
    cls = ADAPTERS.get(provider_id)
    return cls() if cls else None


__all__ = [
    "ADAPTERS", "SECOND_WAVE_STATUS", "AdapterHealth", "ArvanCloudAdapter", "AsiatechAdapter", "AviatoAdapter", "ChabokanAdapter", "FeedAdapter", "FeedError", "FerdowsiAdapter", "HostIranAdapter", "InventoryConnector", "IranServerAdapter",
    "LiaraAdapter", "MahanCloudAdapter", "ManualPriceAdapter", "MobinHostAdapter", "PaastaAdapter", "ParsPackAdapter", "ParseError", "ProviderAdapter", "RawCatalog", "SepehrSabzAdapter", "ServerIrAdapter", "SourceBlockedError",
    "SyncPlan", "TrustHostAdapter", "build_feed", "feed_info", "generate_signing_key", "get_adapter", "natural_key", "plan_sync", "read_feed", "sign_feed",
]
