from fastapi import (APIRouter)

from .routes.accounts import account_router
from .routes.threads import thread_router
from .routes.messages import message_router
from .routes.utils import utils_router
from .routes.overview import overview_router
from .routes.groups import group_router
from .routes.accounts_panel import accounts_panel_router
from .routes.dev import dev_router
from .routes.keywords import keywords_router
# from .routes.scenarios import scenario_router

api_router = APIRouter()


api_router.include_router(account_router)
api_router.include_router(thread_router)
api_router.include_router(message_router)
api_router.include_router(utils_router)
api_router.include_router(overview_router)
api_router.include_router(group_router)
api_router.include_router(accounts_panel_router)
api_router.include_router(keywords_router)
api_router.include_router(dev_router)
# api_router.include_router(scenario_router)
