import os
from collections.abc import Mapping
from typing import Any, ClassVar, Optional

import json
import logging

from worlds.AutoWorld import World
import settings
from Options import Option

from . import items, locations, regions, rules, web_world
from . import options as pbr_options  # rename due to a name conflict with World.options
from .items import ITEM_TABLE, item_name_groups
from .locations import LOCATION_TABLE, location_name_groups
from .rom import PBRPatch
from .pokemon_generator import generate_random_pokemon, generate_presets, generate_rental_pass_team

class PBRSettings(settings.Group):
    class PBRRomFile(settings.UserFilePath):
        description = "Pokémon Battle Revolution USA ROM File"
        copy_to = "Pokemon Battle Revolution (USA).iso"
        md5s = [PBRPatch.hash]

    class DolphinPath(settings.UserFilePath):
        """
        Dolphin executable path. Automatically starts rom upon patching completion.
        If using Flatpak, specify the path here.
        """
        is_exe = True
        description = "Dolphin executable path. If using Flatpak, specify this path instead."

    rom_file: PBRRomFile = PBRRomFile(PBRRomFile.copy_to)
    dolphin_path: DolphinPath = DolphinPath(DolphinPath.copy_to)
    auto_start: bool = True

class PBRWorld(World):
    """
    Pokémon Battle Revolution is the series' first game on the Wii. Battle through 10 different Colosseums
    on your way to the rank of Pokétopia Master, all in the mainline games' famous turn-based battles!
    """

    game = "Pokémon Battle Revolution"

    web = web_world.PBRWebWorld()

    settings_key = "pokemon_battle_revolution_settings"
    settings: ClassVar[PBRSettings]

    ut_can_gen_without_yaml = True

    options_dataclass = pbr_options.PBROptions
    options: pbr_options.PBROptions

    location_name_to_id: ClassVar[dict[str, int]] = {
        name: data.code for name, data in LOCATION_TABLE.items() if data.code is not None
    }
    item_name_to_id: ClassVar[dict[str, int]] = {
        name: data.code for name, data in ITEM_TABLE.items() if data.code is not None
    }

    item_name_groups: ClassVar[dict[str, set[str]]] = item_name_groups
    location_name_groups: ClassVar[dict[str, set[str]]] = location_name_groups

    origin_region_name = "Menu"
    
    generated_pokemon: list[dict[str, Any]]

    cyndy_team: list[list[int, dict[str, Any]]] = []
    nate_team: list[list[int, dict[str, Any]]] = []
    tommy_team: list[list[int, dict[str, Any]]] = []
    daisy_team: list[list[int, dict[str, Any]]] = []
    joel_team: list[list[int, dict[str, Any]]] = []
    natalie_team: list[list[int, dict[str, Any]]] = []
    

    @staticmethod
    def interpret_slot_data(slot_data: dict[str, Any]) -> dict[str, Any]:
        # Trigger a regen in UT
        return slot_data

    def generate_early(self) -> None:
        # Generate the Pokemon that can be given out at level in yaml.
        if self.options.weaker_pokemon:
            lvl = 30
        else:
            lvl = 50
        if self.options.pokemon_set_type == "presets":
            if lvl == 30:
                from .data.lvl_30_sets import lvl_30_sets as presets
            else: # elif lvl == 50
                from .data.lvl_50_sets import lvl_50_sets as presets
            self.generated_pokemon = generate_presets(presets, lvl)
        else: # elif self.options.pokemon_set_type == "randomized"
            presets = None
            self.generated_pokemon = generate_random_pokemon(self, lvl, False)

        # Generate Rental Pass Teams.
        if self.options.randomize_rental_pass_pokemon:
            from .data.pokemon_data import (
                vanilla_cyndy_team, vanilla_nate_team, vanilla_tommy_team,
                vanilla_daisy_team, vanilla_joel_team, vanilla_natalie_team
            )
            logger = logging.getLogger()

            self.cyndy_team = generate_rental_pass_team(self, presets, lvl, vanilla_cyndy_team, False)
            self.nate_team = generate_rental_pass_team(self, presets, lvl, vanilla_nate_team, False)
            self.tommy_team = generate_rental_pass_team(self, presets, lvl, vanilla_tommy_team, False)
            self.daisy_team = generate_rental_pass_team(self, presets, lvl, vanilla_daisy_team, False)
            self.joel_team = generate_rental_pass_team(self, presets, lvl, vanilla_joel_team, False)
            self.natalie_team = generate_rental_pass_team(self, presets, lvl, vanilla_natalie_team, False)

            logger.info(f"Cyndy's Team: {self.cyndy_team}")
            logger.info(f"Nate's Team: {self.nate_team}")
            logger.info(f"Tommy's Team: {self.tommy_team}")
            logger.info(f"Daisy's Team: {self.daisy_team}")
            logger.info(f"Joel's Team: {self.joel_team}")
            logger.info(f"Natalie's Team: {self.natalie_team}")

        re_gen_passthrough = getattr(self.multiworld, "re_gen_passthrough", {})
        if re_gen_passthrough and self.game in re_gen_passthrough:
            slot_data: dict[str, Any] = re_gen_passthrough[self.game]
            
            for key, value in slot_data.items():
                opt: Optional[Option] = getattr(self.options, key, None)
                if opt is not None:
                    setattr(self.options, key, opt.from_any(value))

    def create_regions(self) -> None:
        regions.create_and_connect_regions(self)
        locations.create_all_locations(self)

    def set_rules(self) -> None:
        rules.set_all_rules(self)

    def create_items(self) -> None:
        items.create_all_items(self)

    def create_item(self, name: str) -> items.PBRItem:
        return items.create_item_with_correct_classification(self, name)

    def get_filler_item_name(self) -> str:
        itempool = []
        for item in self.multiworld.itempool:
            if item.player == self.player:
                itempool.append(item)
        return items.get_random_filler_item_name(self, itempool)

    def generate_output(self, output_directory: str) -> None:
        patch = PBRPatch(player=self.player, player_name=self.player_name)

        options_file = self.options.as_dict("randomize_rental_passes", "battlesanity")
        patch.write_file("options.json", json.dumps(options_file).encode('utf-8'))

        out_file_name = self.multiworld.get_out_file_name_base(self.player)
        patch.write(os.path.join(output_directory, f"{out_file_name}{patch.patch_file_ending}"))

    def fill_slot_data(self) -> Mapping[str, Any]:
        slot_data = {
            "pokemon_data": self.generated_pokemon,
            "cyndy_team": self.cyndy_team,
            "nate_team": self.nate_team,
            "tommy_team": self.tommy_team,
            "daisy_team": self.daisy_team,
            "joel_team": self.joel_team,
            "natalie_team": self.natalie_team,
            **self.options.as_dict(
                "death_link",
                "death_link_mode",
                "death_link_group",
                "damage_link",
                "damage_link_group",
                "goal_unlock_method",
                "required_badge_amount",
                "colosseum_clear_count",
                "remove_goal_locations",
                "randomize_rental_passes",
                "battlesanity",
                "randomize_rental_pass_pokemon",
                "ds_game_version",
                toggles_as_bools=True
            ),
        }
        return slot_data
