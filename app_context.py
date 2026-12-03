import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from Accounts import session
from Accounts.account_store import AccountStore
from AI.ai_manager import AIManager
from AI.prompt_builder import PromptBuilder
from AI.provider_chain import ProviderChain
from AI.provider_factory import (build_text_providers, build_vision_providers,
                                 load_provider_config)
from Data.DBStorage import DBStorage
from Data.DataManager import DataManager, create_history_table
from Data.pantry_table import create_pantry_table
from IO.PromptParser.prompt_parser import PromptParser
from ImageScanner.image_annotator import ImageAnnotator
from ImageScanner.ingredient_image_scanner import IngredientImageScanner
from Logic.allergy_rule import AllergyRule
from Logic.appliance_rule import ApplianceRule
from Logic.dietary_rule import DietaryRule
from Logic.difficulty_rule import DifficultyRule
from Logic.duplicate_rule import DuplicateRule
from Logic.expiring_first_rule import ExpiringFirstRule
from Logic.logic_manager import LogicManager
from Logic.meal_swapper import MealSwapper
from Logic.rank_by_cost_rule import RankByCostRule
from Logic.rating_rule import RatingRule
from AI.gemini_video_reader import GeminiVideoReader
from Recipes.recipe_import import RecipeImporter
from Logic.remove_home_rule import RemoveHomeRule
from Logic.spice_rule import SpiceRule
from Logic.variety_rule import VarietyRule
from meal_plan_service import MealPlanService
from Pantry.pantry_manager import PantryManager
from Prices.price_store import PriceStore
from Prices.receipts import ReceiptReader
from Catalogue.cloud_catalogue import CatalogueSync
from Kitchen.appliance_lookup import ApplianceLookup
from Kitchen.appliance_store import ApplianceStore
from Profile.guest_store import GuestStore
from Profile.profile_store import ProfileStore
from Pantry.barcodes import BarcodeStore
from Recipes.recipe_store import RecipeStore

# builds every object the app needs, once, for the GUI (main_gui.py) and the tests

PROJECT_DIR = Path(__file__).resolve().parent
HISTORY_TABLE = "meal_plans"
PANTRY_TABLE = "pantry_items"


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path          # holds affordeat.db; the Docker /data volume
    scan_dir: Path          # photos to scan; boxed copies go in scan_dir/detected
    provider_config: Path   # ai_providers.toml

    @property
    def db_name(self) -> str:
        return str(self.data_dir / "affordeat")   # DBStorage adds ".db"

    @classmethod
    def from_env(cls) -> "AppPaths":
        return cls(
            data_dir=Path(os.getenv("AFFORDEAT_DATA_DIR") or PROJECT_DIR),
            scan_dir=Path(os.getenv("AFFORDEAT_SCAN_DIR") or PROJECT_DIR / "scans"),
            provider_config=Path(os.getenv("AFFORDEAT_AI_CONFIG")
                                 or PROJECT_DIR / "ai_providers.toml"),
        )


@dataclass
class AppContext:
    paths: AppPaths
    account_store: AccountStore             # people and households
    data_manager: DataManager
    pantry_manager: PantryManager
    profile_store: ProfileStore
    guest_store: GuestStore                  # guests without an account, per household
    recipe_store: RecipeStore
    appliance_store: ApplianceStore
    price_store: PriceStore
    appliance_lookup: ApplianceLookup
    logic_manager: LogicManager
    meal_swapper: MealSwapper
    meal_plan_service: MealPlanService
    prompt_parser: PromptParser
    recipe_importer: RecipeImporter          # websites and pasted text -> recipe drafts
    scanner: IngredientImageScanner | None   # None when no vision provider has a key
    annotator: ImageAnnotator
    barcode_store: BarcodeStore              # barcodes -> products (Open Food Facts, no AI)
    receipt_reader: ReceiptReader            # receipt photos -> lines (1 vision AI call)
    catalogue: CatalogueSync | None = None   # the shared catalogue (Supabase), when set up


# rule order matters: filter, rank cheapest first, liked recipes first and disliked
# last, move meals using expiring
# pantry items to the front, then cut down to the number of meals asked for
def build_logic_manager() -> LogicManager:
    return LogicManager(
        meal_rules=[
            DietaryRule(),                       # rule 1
            AllergyRule(),                       # rule 14
            ApplianceRule(),                     # rule 15
            SpiceRule(),                         # rule 16
            DifficultyRule(),                    # rule 17
            RankByCostRule(),                    # rule 6
            RatingRule(),                        # liked first, disliked last
            ExpiringFirstRule(),                 # rule 8
            VarietyRule(),                       # rule 4
        ],
        grocery_rules=[
            RemoveHomeRule(),                    # rule 2
            DuplicateRule(),                     # rule 3
        ],
    )


# Gemini watching YouTube videos (recipe import), when a Gemini key is set; None otherwise
def _video_reader(env=None):
    env = os.environ if env is None else env
    keys = [env.get("GEMINI_API_KEY"), env.get("GEMINI_API_KEY_2")]
    if not any(keys):
        return None
    try:
        return GeminiVideoReader(keys)
    except RuntimeError:
        return None


# the app was first called Smart-Grocer: keep the data saved under the old name
def _move_old_database(data_dir: Path) -> None:
    old, new = data_dir / "smart_grocer.db", data_dir / "affordeat.db"
    if old.exists() and not new.exists():
        old.rename(new)


# the desktop app: everything is for the person chosen to use this computer
def use_desktop_person(context: AppContext) -> None:
    accounts = context.account_store
    session.set_default(accounts.who(accounts.desktop_user()))


def build_app_context(paths: AppPaths | None = None, env=None) -> AppContext:
    load_dotenv(PROJECT_DIR / ".env")
    paths = paths or AppPaths.from_env()
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    _move_old_database(paths.data_dir)

    db_name = paths.db_name
    account_store = AccountStore(db_name)   # first: the other stores ask who's using it
    create_history_table(db_name, HISTORY_TABLE)
    create_pantry_table(db_name)
    data_manager = DataManager(DBStorage("sqlite", db_name, HISTORY_TABLE))
    pantry_manager = PantryManager(DBStorage("sqlite", db_name, PANTRY_TABLE), db_name)
    profile_store = ProfileStore(db_name)
    recipe_store = RecipeStore(db_name)
    appliance_store = ApplianceStore(db_name)
    price_store = PriceStore(db_name)

    config = load_provider_config(paths.provider_config)
    planners = build_text_providers(config.get("meal_planner", []), env)
    readers = (build_text_providers(config["message_reader"], env)
               if "message_reader" in config else planners)
    vision = build_vision_providers(config.get("vision", []), env)
    lookups = (build_text_providers(config["appliance_lookup"], env)
               if "appliance_lookup" in config else readers)
    # the shared catalogue: SUPABASE_URL and SUPABASE_KEY in .env (Catalogue/supabase.sql)
    catalogue = CatalogueSync.from_env(db_name, recipe_store, appliance_store, price_store,
                                       env)

    ai_manager = AIManager(planners, PromptBuilder(PROJECT_DIR / "meal_plan_prompt.txt"))
    logic_manager = build_logic_manager()
    # without any reader, PromptParser still works with its own text matching
    read_with_ai = ProviderChain(readers).get_response if readers else None
    prompt_parser = PromptParser(ask_ai=read_with_ai)

    return AppContext(
        paths=paths,
        account_store=account_store,
        data_manager=data_manager,
        pantry_manager=pantry_manager,
        profile_store=profile_store,
        guest_store=profile_store.guests,
        recipe_store=recipe_store,
        appliance_store=appliance_store,
        price_store=price_store,
        appliance_lookup=ApplianceLookup(
            appliance_store, ProviderChain(lookups).get_response if lookups else None,
            catalogue=catalogue),
        logic_manager=logic_manager,
        meal_swapper=MealSwapper(logic_manager),
        meal_plan_service=MealPlanService(ai_manager, logic_manager, data_manager,
                                          profile_store, recipe_store, appliance_store,
                                          price_store),
        prompt_parser=prompt_parser,
        recipe_importer=RecipeImporter(recipe_store, price_store, read_with_ai,
                                       vision=vision, video=_video_reader(env)),
        scanner=IngredientImageScanner(vision) if vision else None,
        annotator=ImageAnnotator(str(paths.scan_dir / "detected")),
        barcode_store=BarcodeStore(db_name),
        receipt_reader=ReceiptReader(vision, stores=price_store.stores),
        catalogue=catalogue,
    )
