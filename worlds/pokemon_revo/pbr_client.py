import asyncio
import traceback
import json
import time
import random
import zipfile
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

import dolphin_memory_engine as dme

import Patch
import Utils
from worlds.AutoWorld import AutoWorldRegister
from CommonClient import get_base_parser, gui_enabled, logger, server_loop

tracker_loaded = False
try:
    from worlds.tracker.TrackerClient import TrackerGameContext as SuperContext
    from worlds.tracker.TrackerClient import TrackerCommandProcessor as SuperCommandProcessor
    tracker_loaded = True
except ModuleNotFoundError:
    from CommonClient import CommonContext as SuperContext
    from CommonClient import ClientCommandProcessor as SuperCommandProcessor

from NetUtils import ClientStatus

if TYPE_CHECKING:
    import kvui

from .items import ITEM_TABLE, LOOKUP_ID_TO_NAME
from .locations import LOCATION_TABLE
from .pokemon_generator import pid_to_ability_for_species, pid_to_gender_for_species
from .data.gen4_pokemon_structure import Gen4Pokemon, decode_text
from .data.pokemon_data import id_to_mon, mon_to_id, id_to_ability, ability_to_id, id_to_item, id_to_type, pokemon_data, move_to_id, move_data, id_to_nature, bit_to_gender, id_to_exp_curve

CONNECTION_REFUSED_GAME_STATUS = (
    "Dolphin failed to connect. Please load a randomized ROM for Pokémon Battle Revolution. Trying again in 5 seconds..."
)
CONNECTION_REFUSED_SAVE_STATUS = (
    "Dolphin connected, but the detected save file was not made for this Multiworld. Trying again in 5 seconds..."
)
CONNECTION_LOST_STATUS = (
    "Dolphin connection was lost. Please restart your emulator and make sure Pokémon Battle Revolution is running."
)
CONNECTION_CONNECTED_STATUS = "Dolphin connected successfully."
CONNECTION_INITIAL_STATUS = "Dolphin connection has not been initiated."
CONNECTION_CONNECTED_SAVE_STATUS = (
    "The save file was identified as properly made for this Multiworld. Connection successful."
)

# This address contains a pointer to the starting address of the save file in memory.
SAVE_FILE_FIND_ADDR = 0x8045DE80

# The offset for the address that contains the currently loaded save profile's index.
SAVE_SLOT_CURRENT = 0x50

# The offset from the start of the save file to the first profile.
SAVE_SLOT_START = 0x380

# The offset from the first save profile to every one past it.
SAVE_SLOT_OFFSET = 0x6FF00

# A custom string in the save file, used to check if it was made with an AP ROM.
AP_SAVE_CHECK = 0x69000

# The Player's slot name, placed in the save file.
# Used to check if the client is reading the correct save for the multiworld
SAVE_SLOT_NAME = 0x69004

# The multiworld's seed, placed in the save file.
# Used to check if the client is reading the correct save for the multiworld
SAVE_SEED = 0x69014

# The expected index for the following item that should be received.
EXPECTED_INDEX_OFFSET = 0x6901E

# The offset containing the player's Pokétopia Badges.
BADGE_COUNT = 0x69020

# Offset for a custom bitfield that tracks your unlocked Rental Passes.
# This is needed so that the game won't remove your unlocked Rental Passes when doing the checks in Gateway.
PASS_UNLOCK_BITFIELD = 0x69022

# Offset for the unlocked Colosseums bitfield.
# Byte 1 is for Gateway, Main Street, Waterfall and Neon Colosseums.
# Byte 2 is for Crystal, Sunny Park, Magma, Courtyard, Sunset and Stargazer Colosseums.
COLOSSEUMS_BITFIELD = 0x12508

# Offset for Player's Poké Coupons.
POKE_COUPONS = 0x124E1

# Offset for Battle Passes
BATTLE_PASS_OFFSET = 0x134D8

# Size of Rental/Battle Passes.
BATTLE_PASS_SIZE = 0x6EC

# Offset for Pokémon on a Battle Pass.
BATTLE_PASS_PKMN_OFFSET = 0x1FC

# Size of Pokémon Struct
PKMN_SIZE = 0x88

# Offset for Player's Copied Pokémon Boxes
PKMN_BOXES_OFFSET = 0x5F8

# Size of a Pokémon Box
PKMN_BOX_SIZE = 0xFF0

# Offset for the Start of Each Rental Pass
CYNDY_PASS_OFFSET = 0x234F4
NATE_PASS_OFFSET = 0x23BE0
TOMMY_PASS_OFFSET = 0x242CC
DAISY_PASS_OFFSET = 0x249B8
JOEL_PASS_OFFSET = 0x250A4
NATALIE_PASS_OFFSET = 0x25790

# The expected index for the following Pokémon that should be received.
PKMN_EXPECTED_IDX_OFFSET = 0x6902D

# Data Storage Keys
AP_COLOSSEUMS_CLEARED_KEY = "pbr_colosseums_cleared_%i"
AP_ITEM_QUEUE_KEY = "pbr_battle_item_queue_%i"
AP_ITEM_QUEUE_IDXS_KEY = "pbr_battle_item_queue_idxs_%i"
AP_DEATH_LINK_KEY = "pbr_death_link_%i"
AP_DEATH_LINK_MODE_KEY = "pbr_death_link_mode_%i"
AP_DEATH_LINK_GROUP_KEY = "pbr_death_link_group_%i"
AP_DAMAGE_LINK_KEY = "pbr_damage_link_%i"
AP_DAMAGE_LINK_GROUP_KEY = "pbr_damage_link_group_%i"
AP_PKMN_QUEUE_KEY = "pbr_pkmn_queue_%i"
AP_PKMN_QUEUE_IDXS_KEY = "pbr_pkmn_queue_idxs_%i"
AP_WAITING_FOR_TRADE_KEY = "pbr_waiting_for_wonder_trade_%i"
AP_QUEUED_RECEIVED_TRADE_KEY = "pbr_queued_received_trade_%i"


class PBRCommandProcessor(SuperCommandProcessor):
    """
    Command Processor for Pokémon Battle Revolution client commands.

    This class handles commands specific to Pokémon Battle Revolution.
    """

    def __init__(self, ctx: SuperContext):
        """
        Initialize the command processor with the provided context.

        :param ctx: Context for the client.
        """
        super().__init__(ctx)

    def _cmd_dolphin(self) -> None:
        """
        Display the current Dolphin emulator connection status.
        """
        if isinstance(self.ctx, PBRContext):
            logger.info(f"Dolphin Status: {self.ctx.dolphin_status}")

    def _cmd_death_link(self) -> None:
        """
        Turn Death Link on or off.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is not None:
                self.ctx.trigger_death = False
                self.ctx.has_got_pkmn_faint_data = False
                self.ctx.deathlink_pkmn_idx = 0
                self.ctx.pkmn_faint_status.clear()
                setting = not f"DeathLink{self.ctx.death_link_group}" in self.ctx.tags
                if setting:
                    logger.info("Death Link enabled.")
                else:
                    logger.info("Death Link disabled.")
                key = AP_DEATH_LINK_KEY % self.ctx.slot
                Utils.async_start(self.ctx.update_death_link(setting))
                Utils.async_start(
                    self.ctx.update_server_variable(key, int(setting == 1))
                )
            else:
                logger.info("Please connect to a multiworld first.")

    def _cmd_death_link_mode(self) -> None:
        """
        Change the Death Link Mode between Battle Loss and Pokémon Faint.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is not None:
                if not self.ctx.has_send_death:
                    self.ctx.trigger_death = False
                    self.ctx.has_got_pkmn_faint_data = False
                    self.ctx.deathlink_pkmn_idx = 0
                    self.ctx.pkmn_faint_status.clear()
                    setting = int(not bool(self.ctx.death_link_mode) == 1)
                    if setting == 1:
                        logger.info("Set Death Link Mode to Pokémon Faint")
                    else:
                        logger.info("Set Death Link Mode to Battle Loss")
                    key = AP_DEATH_LINK_MODE_KEY % self.ctx.slot
                    self.ctx.death_link_mode = setting
                    Utils.async_start(
                        self.ctx.update_server_variable(key, setting)
                    )
                else:
                    logger.info("Error: A recently received/sent Death Link is still being processed. Please try again later.")
            else:
                logger.info("Error: Please connect to a multiworld first.")

    def _cmd_death_link_group(self, group='') -> None:
        """
        Change the current Death Link Group.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is not None:
                if group == '':
                    logger.info(f'Set Death Link Group to Empty')
                else:
                    logger.info(f'Set Death Link Group to "{group}"')
                key = AP_DEATH_LINK_GROUP_KEY % self.ctx.slot
                Utils.async_start(self.ctx.update_death_link_group(group))
                Utils.async_start(
                    self.ctx.update_server_variable(key, group)
                )
            else:
                logger.info("Please connect to a multiworld first.")

    def _cmd_damage_link(self) -> None:
        """
        Turn Damage Link on or off.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is not None:
                self.ctx.pkmn_hp.clear()
                self.ctx.has_got_pkmn_dmg_data = False
                self.ctx.dmglink_pkmn_idx = 0
                self.ctx.damage_points = 0
                setting = not f"SharedDamage{self.ctx.damage_link_group}" in self.ctx.tags
                if setting:
                    logger.info("Damage Link enabled.")
                else:
                    logger.info("Damage Link disabled.")
                key = AP_DAMAGE_LINK_KEY % self.ctx.slot
                Utils.async_start(self.ctx.update_damage_link(setting))
                Utils.async_start(
                    self.ctx.update_server_variable(key, int(setting == 1))
                )
            else:
                logger.info("Please connect to a multiworld first.")

    def _cmd_damage_link_group(self, group='') -> None:
        """
        Change the current Damage Link Group.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is not None:
                if group == '':
                    logger.info(f'Set Damage Link Group to Empty')
                else:
                    logger.info(f'Set Damage Link Group to "{group}"')
                key = AP_DAMAGE_LINK_GROUP_KEY % self.ctx.slot
                Utils.async_start(self.ctx.update_damage_link_group(group))
                Utils.async_start(
                    self.ctx.update_server_variable(key, group)
                )
            else:
                logger.info("Please connect to a multiworld first.")

    async def _cmd_release_pokemon(self, box=None, slot=None) -> None:
        """
        Releases a Pokémon.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is None:
                logger.info("Error: Please connect to a server first.")
                return
            elif not check_correct_save(self.ctx):
                logger.info("Error: Please load into a save file made for this multiworld first.")
                return
            elif box == None or slot == None:
                logger.info("Error: Please insert the Pokémon's box and slot number into the command.")
                return
            try:
                box = int(box) - 1
                slot = int(slot) - 1
            except ValueError:
                logger.info("Error: Please enter a number for the Pokémon's box and slot.")
                return
            if box < 0 or box > 17:
                logger.info("Error: Invalid box number. Please insert a number from 1 to 18.")
                return
            elif slot < 0 or slot > 29:
                logger.info("Error: Invalid slot number. Please insert a number from 1 to 30.")
                return
            save_file_address = find_save_file_address()
            pkmn_offset = PKMN_BOXES_OFFSET + PKMN_BOX_SIZE * box + PKMN_SIZE * slot
            pkmn = dme.read_bytes(save_file_address + pkmn_offset, PKMN_SIZE)
            if int.from_bytes(pkmn, byteorder="big") == 0:
                logger.info("Error: No Pokémon was found in the specified box.")
                return
            pkmn = Gen4Pokemon.create_from_binary(pkmn)
            if pkmn.species in [mon_to_id["Deoxys-Normal"], mon_to_id["Deoxys-Attack"], mon_to_id["Deoxys-Defense"], mon_to_id["Deoxys-Speed"]]:
                species = "Deoxys"
            elif pkmn.species in [mon_to_id["Wormadam-Plant"], mon_to_id["Wormadam-Sandy"], mon_to_id["Wormadam-Trash"]]:
                species = "Wormadam"
            else:
                species = id_to_mon[pkmn.species]
            if bool(pkmn.ivs & 0x1):
                logger.info(f"Are you sure you want to release {pkmn.nickname} from box {box + 1}, slot {slot + 1}?\n[Y/N/I]")
            else:
                logger.info(f"Are you sure you want to release {pkmn.nickname} the {species} from box {box + 1}, slot {slot + 1}?\n[Y/N/I]")
            while True:
                answer = (await self.ctx.console_input()).upper()
                if answer in ["Y","YES"]:
                    dme.write_bytes(save_file_address + pkmn_offset, 0x0.to_bytes(PKMN_SIZE, byteorder="big"))
                    logger.info(f"{pkmn.nickname} was released. Goodbye, {pkmn.nickname}!")
                    break
                elif answer in ["N","NO"]:
                    logger.info(f"Release cancelled. {pkmn.nickname} was not released.")
                    break
                elif answer in ["I","INFO","INFORMATION"]:
                    id_to_move = {v: k for k, v in move_to_id.items()}
                    logger.info(f"""Nickname: {pkmn.nickname} | Species: {species} | Gender: {bit_to_gender[(pkmn.flagsB >> 5) & 3]}
Type 1: {id_to_type[pokemon_data[pkmn.species]['type1']]} | Type 2: {id_to_type[pokemon_data[pkmn.species]['type2']]}
Ability: {id_to_ability[pkmn.ability]} | Item: {id_to_item[pkmn.held_item]} | Nature: {id_to_nature[(pkmn.personality_value % 100) % 25]}
Moves: {id_to_move[pkmn.move1]}/{id_to_move[pkmn.move2]}/{id_to_move[pkmn.move3]}/{id_to_move[pkmn.move4]}
IVs: {pkmn.ivs >> 27 & 31}/{pkmn.ivs >> 22 & 31}/{pkmn.ivs >> 17 & 31}/{pkmn.ivs >> 7 & 31}/{pkmn.ivs >> 2 & 31}/{pkmn.ivs >> 12 & 31}
EVs: {pkmn.hp_ev}/{pkmn.atk_ev}/{pkmn.def_ev}/{pkmn.spa_ev}/{pkmn.spd_ev}/{pkmn.spe_ev}""")
                    logger.info(f"Would you like to release {pkmn.nickname}? [Y/N/I]")
                    continue
                else:
                    logger.info("Error: Please answer with \"Y\", \"N\" or \"I\".")
                    continue

    async def _cmd_send_wonder_trade(self, box=None, slot=None) -> None:
        """
        Send out a Pokémon to Wonder Trade.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is None:
                logger.info("Error: Please connect to a server first.")
                return
            elif not check_correct_save(self.ctx):
                logger.info("Error: Please load into a save file made for this multiworld first.")
                return
            elif box == None or slot == None:
                logger.info("Error: Please insert the Pokémon's box and slot number into the command.")
                return
            elif self.ctx.queued_received_trade is not None:
                logger.info("There's a trade currently pending. Use /receive_wonder_trade to complete the trade before sending another Pokémon.")
                return
            elif self.ctx.waiting_for_wonder_trade:
                logger.info("There's a trade currently pending. Please wait until you receive a Pokémon before sending another.")
                return
            try:
                box = int(box) - 1
                slot = int(slot) - 1
            except ValueError:
                logger.info("Error: Please enter a number for the Pokémon's box and slot.")
                return
            if box < 0 or box > 17:
                logger.info("Error: Invalid box number. Please insert a number from 1 to 18.")
                return
            elif slot < 0 or slot > 29:
                logger.info("Error: Invalid slot number. Please insert a number from 1 to 30.")
                return
            save_file_address = find_save_file_address()
            pkmn_offset = PKMN_BOXES_OFFSET + PKMN_BOX_SIZE * box + PKMN_SIZE * slot
            pkmn = dme.read_bytes(save_file_address + pkmn_offset, PKMN_SIZE)
            if int.from_bytes(pkmn, byteorder="big") == 0:
                logger.info("Error: No Pokémon was found in the specified box.")
                return
            pkmn = Gen4Pokemon.create_from_binary(pkmn)
            if pkmn.species in [mon_to_id["Deoxys-Normal"], mon_to_id["Deoxys-Attack"], mon_to_id["Deoxys-Defense"], mon_to_id["Deoxys-Speed"]]:
                species = "Deoxys"
            elif pkmn.species in [mon_to_id["Wormadam-Plant"], mon_to_id["Wormadam-Sandy"], mon_to_id["Wormadam-Trash"]]:
                species = "Wormadam"
            else:
                species = id_to_mon[pkmn.species]
            if bool(pkmn.ivs & 0x1):
                logger.info(f"Are you sure you want to send {pkmn.nickname} from box {box + 1}, slot {slot + 1} to Wonder Trade?\n[Y/N/I]")
            else:
                logger.info(f"Are you sure you want to send {pkmn.nickname} the {species} from box {box + 1}, slot {slot + 1} to Wonder Trade?\n[Y/N/I]")
            while True:
                answer = (await self.ctx.console_input()).upper()
                if answer in ["Y","YES"]:
                    logger.info(f"Sending {pkmn.nickname} to Wonder Trade...")
                    await wonder_trade_send(self.ctx, pkmn.build_wonder_trade_json())
                    logger.info(f"{pkmn.nickname} was sent to Wonder Trade! You'll be notified when a trade has been found.")
                    dme.write_bytes(save_file_address + pkmn_offset, 0x0.to_bytes(PKMN_SIZE, byteorder="big"))
                    self.ctx.waiting_for_wonder_trade = True
                    waiting_for_trade_key = AP_WAITING_FOR_TRADE_KEY % self.ctx.slot
                    Utils.async_start(self.ctx.update_server_variable(waiting_for_trade_key, self.ctx.waiting_for_wonder_trade))
                    break
                elif answer in ["N","NO"]:
                    logger.info(f"Cancelling Wonder Trade. {pkmn.nickname} was not sent out.")
                    break
                elif answer in ["I","INFO","INFORMATION"]:
                    id_to_move = {v: k for k, v in move_to_id.items()}
                    logger.info(f"""Nickname: {pkmn.nickname} | Species: {species} | Gender: {bit_to_gender[(pkmn.flagsB >> 5) & 3]}
Type 1: {id_to_type[pokemon_data[pkmn.species]['type1']]} | Type 2: {id_to_type[pokemon_data[pkmn.species]['type2']]}
Ability: {id_to_ability[pkmn.ability]} | Item: {id_to_item[pkmn.held_item]} | Nature: {id_to_nature[(pkmn.personality_value % 100) % 25]}
Moves: {id_to_move[pkmn.move1]}/{id_to_move[pkmn.move2]}/{id_to_move[pkmn.move3]}/{id_to_move[pkmn.move4]}
IVs: {pkmn.ivs >> 27 & 31}/{pkmn.ivs >> 22 & 31}/{pkmn.ivs >> 17 & 31}/{pkmn.ivs >> 7 & 31}/{pkmn.ivs >> 2 & 31}/{pkmn.ivs >> 12 & 31}
EVs: {pkmn.hp_ev}/{pkmn.atk_ev}/{pkmn.def_ev}/{pkmn.spa_ev}/{pkmn.spd_ev}/{pkmn.spe_ev}""")
                    logger.info(f"Would you like to send out {pkmn.nickname} to Wonder Trade? [Y/N/I]")
                    continue
                else:
                    logger.info("Error: Please answer with \"Y\", \"N\" or \"I\".")
                    continue

    def _cmd_receive_wonder_trade(self) -> None:
        """
        Receive a Pokémon from Wonder Trade.
        """
        if isinstance(self.ctx, PBRContext):
            if self.ctx.slot is None:
                logger.info("Error: Please connect to a server first.")
                return
            elif not check_correct_save(self.ctx):
                logger.info("Error: Please load into a save file made for this multiworld first.")
                return
            elif self.ctx.queued_received_trade is None:
                if self.ctx.waiting_for_wonder_trade:
                    logger.info("No Pokémon have been found yet. Please wait until a Pokémon has been found before trying again.")
                else:
                    logger.info("There is no currently pending trade. Please use /send_wonder_trade to send out a Pokémon first.")
                return
            save_file_address = find_save_file_address()
            box_idx = 0
            slot_idx = 0
            pkmn_slot_offset = 0
            while box_idx < 18:
                pkmn_slot_offset = 0x5f8 + PKMN_BOX_SIZE * box_idx + PKMN_SIZE * slot_idx
                if int.from_bytes(dme.read_bytes(save_file_address + pkmn_slot_offset, PKMN_SIZE), byteorder="big") == 0:
                    break
                else:
                    pkmn_slot_offset = 0
                    slot_idx += 1
                    if slot_idx > 29:
                        box_idx += 1
                        slot_idx = 0
            if pkmn_slot_offset == 0:
                logger.info("Error: All boxes are full. Please release a Pokémon before trying again.")
                return
            pkmn = Gen4Pokemon.create_from_wonder_trade_json(self.ctx.queued_received_trade)
            dme.write_bytes(save_file_address + pkmn_slot_offset, pkmn.build_binary())
            logger.info(f"{pkmn.nickname} was received from Wonder Trade!")
            self.ctx.queued_received_trade = None
            queue_receive_trade_key = AP_QUEUED_RECEIVED_TRADE_KEY % self.ctx.slot
            Utils.async_start(self.ctx.update_server_variable(queue_receive_trade_key, self.ctx.queued_received_trade))


class PBRContext(SuperContext):
    """
    The context for Pokémon Battle Revolution client.

    This class manages all interactions with the Dolphin emulator and the Archipelago server for Pokémon Battle Revolution.
    """

    command_processor = PBRCommandProcessor
    game: str = "Pokémon Battle Revolution"
    tags = {"AP"}
    items_handling: int = 0b111
    slot_data = dict[str, Any]
    colosseums_cleared: list = []
    has_got_pkmn_faint_data: bool = False
    pkmn_faint_status: list = []
    deathlink_pkmn_idx: int = 0
    has_got_pkmn_dmg_data: bool = False
    dmglink_pkmn_idx: int = 0
    pkmn_hp: list = []
    battle_item_queue: list = []
    battle_item_queue_idxs: list = []
    trigger_death: bool = False
    damage_points: float = 0
    correct_save: bool = False
    pkmn_queue: list = []
    pkmn_queue_idxs: list = []
    waiting_for_wonder_trade: bool = False
    wonder_trade_update_event: asyncio.Event = asyncio.Event()
    latest_wonder_trade_reply: dict = {}
    wonder_trade_cooldown: int = 5000
    wonder_trade_cooldown_timer: int = 0
    queued_received_trade: Optional[str] = None

    def __init__(self, server_address: Optional[str], password: Optional[str]) -> None:
        """
        Initialize the PBR context.

        :param server_address: Address of the Archipelago server.
        :param password: Password for server authentication.
        """

        super().__init__(server_address, password)
        self.dolphin_sync_task: Optional[asyncio.Task[None]] = None
        self.dolphin_status: str = CONNECTION_INITIAL_STATUS
        self.awaiting_rom: bool = False
        self.slot_data = {}
        self.has_send_death: bool = False
        self.death_link_mode: int = 0
        self.death_link_group: str = ""
        self.can_send_damagelink: bool = True
        self.damage_link_group: str = ""
        self.last_damage_link: float = time.time()

    async def disconnect(self, allow_autoreconnect: bool = False) -> None:
        """
        Disconnect the client from the server and reset game state variables.

        :param allow_autoreconnect: Allow the client to auto-reconnect to the server. Defaults to `False`.

        """
        self.auth = None
        self.has_got_pkmn_faint_data = False
        self.pkmn_faint_status.clear()
        self.deathlink_pkmn_idx = 0
        self.has_got_pkmn_dmg_data = False
        self.pkmn_hp.clear()
        self.dmglink_pkmn_idx = 0
        self.trigger_death = False
        self.damage_points = 0
        self.battle_item_queue.clear()
        self.battle_item_queue_idxs.clear()
        self.colosseums_cleared.clear()
        self.correct_save = False
        self.pkmn_queue.clear()
        self.pkmn_queue_idxs.clear()
        await super().disconnect(allow_autoreconnect)

    async def server_auth(self, password_requested: bool = False) -> None:
        """
        Authenticate with the Archipelago server.

        :param password_requested: Whether the server requires a password. Defaults to `False`.
        """
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        #if not self.auth:
        #    if self.awaiting_rom:
        #        return
        #    self.awaiting_rom = True
        #    logger.info("Awaiting connection to Dolphin to get player information.")
        #    return
        await self.get_username()
        await self.send_connect()

    def on_package(self, cmd: str, args: dict[str, Any]) -> None:
        """
        Handle incoming packages from the server.

        :param cmd: The command received from the server.
        :param args: The command arguments.
        """
        super().on_package(cmd, args)
        if cmd == "Connected":
            self.slot_data = args["slot_data"]
            keys = [
                AP_COLOSSEUMS_CLEARED_KEY % self.slot,
                AP_ITEM_QUEUE_KEY % self.slot,
                AP_ITEM_QUEUE_IDXS_KEY % self.slot,
                AP_DEATH_LINK_GROUP_KEY % self.slot,
                AP_DEATH_LINK_KEY % self.slot,
                AP_DEATH_LINK_MODE_KEY % self.slot,
                AP_DAMAGE_LINK_GROUP_KEY % self.slot,
                AP_DAMAGE_LINK_KEY % self.slot,
                AP_PKMN_QUEUE_KEY % self.slot,
                AP_PKMN_QUEUE_IDXS_KEY % self.slot,
                AP_WAITING_FOR_TRADE_KEY % self.slot,
                AP_QUEUED_RECEIVED_TRADE_KEY % self.slot,
            ]
            for key in keys:
                Utils.async_start(self.send_msgs([{"cmd": "Get", "keys": [key]}]))
            Utils.async_start(self.send_msgs([{
                "cmd": "SetNotify",
                "keys": [f"pokemon_wonder_trades_{self.team}"],
            }, {
                "cmd": "Set",
                "key": f"pokemon_wonder_trades_{self.team}",
                "default": {"_lock": 0},
                "operations": [{"operation": "default", "value": None}]  # value is ignored
            }]))
        elif cmd == "Retrieved":
            requested_keys_dict = args["keys"]
            if self.slot is not None:
                keys = {
                    AP_COLOSSEUMS_CLEARED_KEY % self.slot: {"default": []},
                    AP_ITEM_QUEUE_KEY % self.slot: {"default": []},
                    AP_ITEM_QUEUE_IDXS_KEY % self.slot: {"default": []},
                    AP_DEATH_LINK_GROUP_KEY % self.slot: {"default": self.slot_data["death_link_group"]},
                    AP_DEATH_LINK_KEY % self.slot: {"default": self.slot_data["death_link"]},
                    AP_DEATH_LINK_MODE_KEY % self.slot: {"default": self.slot_data["death_link_mode"]},
                    AP_DAMAGE_LINK_GROUP_KEY % self.slot: {"default": self.slot_data["damage_link_group"]},
                    AP_DAMAGE_LINK_KEY % self.slot: {"default": self.slot_data["damage_link"]},
                    AP_PKMN_QUEUE_KEY % self.slot: {"default": []},
                    AP_PKMN_QUEUE_IDXS_KEY % self.slot: {"default": []},
                    AP_WAITING_FOR_TRADE_KEY % self.slot: {"default": False},
                    AP_QUEUED_RECEIVED_TRADE_KEY % self.slot: {"default": None},
                }
                for key, data in keys.items():
                    if key in requested_keys_dict:
                        value = requested_keys_dict[key]
                        if value is None:
                            Utils.async_start(self.update_server_variable(key, data["default"]))
                            if key == AP_DEATH_LINK_KEY % self.slot:
                                Utils.async_start(self.update_death_link(data["default"]))
                            elif key == AP_DEATH_LINK_GROUP_KEY % self.slot:
                                Utils.async_start(self.update_death_link_group(data["default"]))
                            elif key == AP_DEATH_LINK_MODE_KEY % self.slot:
                                self.death_link_mode = data["default"]
                            elif key == AP_DAMAGE_LINK_KEY % self.slot:
                                Utils.async_start(self.update_damage_link(data["default"]))
                            elif key == AP_DAMAGE_LINK_GROUP_KEY % self.slot:
                                Utils.async_start(self.update_damage_link_group(data["default"]))
                        else:
                            if key == AP_COLOSSEUMS_CLEARED_KEY % self.slot:
                                self.colosseums_cleared = value
                            elif key == AP_ITEM_QUEUE_KEY % self.slot:
                                self.battle_item_queue = value
                            elif key == AP_ITEM_QUEUE_IDXS_KEY % self.slot:
                                self.battle_item_queue_idxs = value
                            elif key == AP_PKMN_QUEUE_KEY % self.slot:
                                self.pkmn_queue = value
                            elif key == AP_PKMN_QUEUE_IDXS_KEY % self.slot:
                                self.pkmn_queue_idxs = value
                            elif key == AP_WAITING_FOR_TRADE_KEY % self.slot:
                                self.waiting_for_wonder_trade = value
                            elif key == AP_QUEUED_RECEIVED_TRADE_KEY % self.slot:
                                self.queued_received_trade = value
                            elif key == AP_DEATH_LINK_KEY % self.slot:
                                Utils.async_start(self.update_death_link(value))
                            elif key == AP_DEATH_LINK_GROUP_KEY % self.slot:
                                Utils.async_start(self.update_death_link_group(value))
                            elif key == AP_DEATH_LINK_MODE_KEY % self.slot:
                                self.death_link_mode = value
                            elif key == AP_DAMAGE_LINK_KEY % self.slot:
                                Utils.async_start(self.update_damage_link(value))
                            elif key == AP_DAMAGE_LINK_GROUP_KEY % self.slot:
                                Utils.async_start(self.update_damage_link_group(value))
        elif cmd == "Bounced":
            tags = args.get("tags", [])
            if f"DeathLink{self.death_link_group}" in tags and self.last_death_link != args["data"]["time"]:
                self.on_deathlink(args["data"])
            if f"SharedDamage{self.damage_link_group}" in tags and self.last_damage_link != args["data"]["time"]:
                self.on_damagelink(args["data"])
        elif cmd == "SetReply":
            if args.get("key", "") == f"pokemon_wonder_trades_{self.team}":
                self.latest_wonder_trade_reply = args
                self.wonder_trade_update_event.set()

    def on_deathlink(self, data: dict[str, Any]) -> None:
        """
        Handle a DeathLink event.
    
        :param data: The data associated with the DeathLink event.
        """
        super().on_deathlink(data)
        self.trigger_death = True

    def on_damagelink(self, data: dict[str, Any]) -> None:
        """
        Handle a DamageLink event.

        :param data: The data associated with the DamageLink event.
        """
        sender_slot = data.get("source", "")
        sender_uuid = data.get("uuid", "")
        if sender_slot == self.player_names[self.slot] and sender_uuid == Utils.get_unique_identifier():
            return
        self.last_damage_link = max(data["time"], self.last_damage_link)
        damage = data.get("damage_points", 0)
        text = data.get("cause", "")
        if text:
            logger.info(f"DamageLink: {text}")
        else:
            logger.info(f"DamageLink: Received {damage} damage from {data['source']}")
        self.damage_points += float(damage)

    async def send_death(self, death_text: str = ""):
        """Helper function to send a deathlink using death_text as the unique death cause string."""
        if self.server and self.server.socket:
            logger.info("DeathLink: Sending death to your friends...")
            self.last_death_link = time.time()
            await self.send_msgs([{
                "cmd": "Bounce", "tags": [f"DeathLink{self.death_link_group}"],
                "data": {
                    "time": self.last_death_link,
                    "source": self.player_names[self.slot],
                    "cause": death_text
                }
            }])

    async def send_damage(self, damage: int, damage_text: str = ""):
        """Helper function to send a damagelink using damage_text as the unique damage cause string."""
        if self.server and self.server.socket:
            logger.info(f"DamageLink: Sending {damage} damage")
            self.last_damage_link = time.time()
            await self.send_msgs([{
                "cmd": "Bounce", "tags": [f"SharedDamage{self.damage_link_group}"],
                "data": {
                    "time": time.time(),
                    "uuid": Utils.get_unique_identifier(),
                    "source": self.player_names[self.slot],
                    "damage_points": damage,
                    "cause": damage_text
                },
            }])

    async def update_death_link(self, death_link: bool):
        """
        Helper function to set Death Link connection tag on/off and update the connection if already connected.
        """
        old_tags = self.tags.copy()
        if death_link:
            self.tags.add(f"DeathLink{self.death_link_group}")
        else:
            self.tags -= {f"DeathLink{self.death_link_group}"}
        if old_tags != self.tags and self.server and not self.server.socket.closed:
            await self.send_msgs([{"cmd": "ConnectUpdate", "tags": self.tags}])

    async def update_death_link_group(self, group_name: str):
        """
        Helper function to change the Death Link group, updating the connection tag as needed if already connected.
        """
        death_link: bool = f"DeathLink{self.death_link_group}" in self.tags
        if death_link:
            self.tags -= {f"DeathLink{self.death_link_group}"}
        self.death_link_group = group_name
        if death_link:
            self.tags.add(f"DeathLink{self.death_link_group}")
            if self.server and not self.server.socket.closed:
                await self.send_msgs([{"cmd": "ConnectUpdate", "tags": self.tags}])

    async def update_damage_link(self, damage_link: bool):
        """
        Helper function to set Damage Link connection tag on/off and update the connection if already connected.
        """
        old_tags = self.tags.copy()
        if damage_link:
            self.tags.add(f"SharedDamage{self.damage_link_group}")
        else:
            self.tags -= {f"SharedDamage{self.damage_link_group}"}
        if old_tags != self.tags and self.server and not self.server.socket.closed:
            await self.send_msgs([{"cmd": "ConnectUpdate", "tags": self.tags}])
    
    async def update_damage_link_group(self, group_name: str):
        """
        Helper function to change the Damage Link group, updating the connection tag as needed if already connected.
        """
        damage_link: bool = f"SharedDamage{self.damage_link_group}" in self.tags
        if damage_link:
            self.tags -= {f"SharedDamage{self.damage_link_group}"}
        self.damage_link_group = group_name
        if damage_link:
            self.tags.add(f"SharedDamage{self.damage_link_group}")
            if self.server and not self.server.socket.closed:
                await self.send_msgs([{"cmd": "ConnectUpdate", "tags": self.tags}])

    async def update_server_variable(self, variable_key: str, variable_value):
        """
        Helper funtion to change the value of a variable in the server.
        """
        if self.slot is not None:
            await self.send_msgs(
                [
                    {
                        "cmd": "Set",
                        "key": variable_key,
                        "default": {},
                        "want_reply": False,
                        "operations": [{"operation": "replace", "value": variable_value}],
                    }
                ]
            )

    def make_gui(self) -> type["kvui.GameManager"]:
        """
        Initialize the GUI for Pokémon Battle Revolution client.

        :return: The client's GUI.
        """
        ui = super().make_gui()
        ui.base_title = "Archipelago Pokémon Battle Revolution Client"
        return ui


def read_short(console_address: int) -> int:
    """
    Read a 2-byte short from Dolphin memory.

    :param console_address: Address to read from.
    :return: The value read from memory.
    """
    return int.from_bytes(dme.read_bytes(console_address, 2), byteorder="big")


def write_short(console_address: int, value: int) -> None:
    """
    Write a 2-byte short to Dolphin memory.

    :param console_address: Address to write to.
    :param value: Value to write.
    """
    dme.write_bytes(console_address, value.to_bytes(2, byteorder="big"))


def read_string(console_address: int, strlen: int) -> str:
    """
    Read a string from Dolphin memory.

    :param console_address: Address to start reading from.
    :param strlen: Length of the string to read.
    :return: The string.
    """
    return dme.read_bytes(console_address, strlen).split(b"\0", 1)[0].decode()


async def give_death(ctx: PBRContext) -> None:
    """
    Trigger a death in-game.

    :param ctx: The Pokémon Battle Revolution client context
    """
    if not check_correct_save(ctx):
        return
    is_in_battle = False
    field_data_addr = 0
    party_data_addr = 0
    pointer_addr = dme.read_word(0x806288C4)
    if pointer_addr >= 0x80000000 and pointer_addr < 0x817fffff:
        pointer_addr = dme.read_word(dme.read_word(pointer_addr + 0x14) + 0x1c)
        if pointer_addr >= 0x90000000 and pointer_addr < 0x933fffff:
            field_data_addr = dme.read_word(pointer_addr + 0x30)
            party_data_addr = dme.read_word(pointer_addr + 0x68)
            is_in_battle = bool(
                field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
                and dme.read_byte(field_data_addr) > 0x0
            )
    if (
        dme.read_word(0x806288C4) != 0
        and field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
        and party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff
        and is_in_battle
        and ctx.trigger_death
        and dme.read_word(field_data_addr + 0x8) != 0x2b
    ):
        ctx.trigger_death = False
        field_data_addr = dme.read_word(pointer_addr + 0x30)
        if ctx.death_link_mode == 0:
            battle_outcome_addr = pointer_addr + 0x23e4
            battle_outcome_value = dme.read_byte(battle_outcome_addr)
            ctx.has_send_death = True
            dme.write_byte(battle_outcome_addr, (battle_outcome_value & 0xfe) | 0x2)
            dme.write_word(field_data_addr + 0x8, 0x2b)
        else:
            ctx.can_send_damagelink = False
            # Check if player is in a Single Battle or Double Battle.
            battle_style = (dme.read_word(pointer_addr + 0x2c) >> 1) & 1
            party_data_addr = dme.read_word(pointer_addr + 0x68)
            ctx.has_send_death = True
            if battle_style == 0:
                pkmn_field_idx = 0
            else:
                pkmn_field_idx = random.randint(0,1) * 2
                pkmn_hp = dme.read_word(field_data_addr + 0x2d8c + 0xc0 * pkmn_field_idx)
                if pkmn_hp <= 0 and pkmn_field_idx == 0:
                    pkmn_field_idx = 2
                elif pkmn_hp <= 0 and pkmn_field_idx == 2:
                    pkmn_field_idx = 0
            pkmn_party_idx = dme.read_byte(field_data_addr + 0x219c + pkmn_field_idx)
            pkmn_party_data = party_data_addr + pkmn_party_idx * 0xa4 + 0x8
            pkmn_offset = 0xc0 * pkmn_field_idx
            pkmn_field_moves = dme.read_bytes(field_data_addr + 0x2d4c + pkmn_offset, 8)
            pkmn_field_pp = dme.read_word(field_data_addr + 0x2d6c + pkmn_offset)
            pkmn = dme.read_bytes(pkmn_party_data, PKMN_SIZE)
            if ctx.has_got_pkmn_faint_data:
                ctx.pkmn_faint_status[pkmn_party_idx] = True
            if ctx.has_got_pkmn_dmg_data:
                ctx.pkmn_hp[pkmn_party_idx] = 0
            ctx.has_send_death = False
            ctx.can_send_damagelink = True
            # Set Pokémon's HP to 0
            dme.write_word(field_data_addr + 0x2d8c + pkmn_offset, 0x0)
            write_short(pkmn_party_data + 0x8e, 0x0)
            if battle_style == 1:
                logger.info(f"DeathLink: {Gen4Pokemon.create_from_binary(pkmn).nickname} fainted!")
            # Set Pokémon's Moves to Splash (Prevents them from doing anything this turn)
            write_short(field_data_addr + 0x2d4c + pkmn_offset, 0x96)
            write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x2, 0x96)
            write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x4, 0x96)
            write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x6, 0x96)
            # Set Pokémon's Moves' PP to 1 (Prevents them from using Struggle instead of Splash)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset, 1)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x1, 1)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x2, 1)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x3, 1)
            # Wait for turn to start.
            while (
                dme.read_byte(field_data_addr) < 0xd
                or dme.read_byte(field_data_addr + 0x1) < 0xd
                or (
                    battle_style == 1
                    and (
                        dme.read_byte(field_data_addr + 0x2) < 0xd
                        or dme.read_byte(field_data_addr + 0x3) < 0xd
                    )
                )
            ) and dme.read_word(field_data_addr + 0x8) != 0x2b:
                await asyncio.sleep(0.01)
            # Wait for turn to end.
            while (
                dme.read_byte(field_data_addr) >= 0xa
                and (
                    battle_style == 0
                    or (
                        dme.read_byte(field_data_addr + 0x2) >= 0xa
                    )
                )
            ) and dme.read_word(field_data_addr + 0x8) != 0x2b:
                await asyncio.sleep(0.01)
            # Reset Changes.
            dme.write_bytes(pkmn_party_data, pkmn)
            if dme.read_byte(field_data_addr + 0x219c + pkmn_field_idx) == pkmn_party_idx:
                dme.write_bytes(field_data_addr + 0x2d4c + pkmn_offset, pkmn_field_moves)
                dme.write_word(field_data_addr + 0x2d6c + pkmn_offset, pkmn_field_pp)
    elif (
        not (field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff)
        and not (party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff)
    ):
        ctx.trigger_death = False


async def give_damage(ctx: PBRContext) -> None:
    """
    Damage the Player's Pokémon

    :param damage: The amount of damage to deal.
    """
    if not check_correct_save(ctx):
        return
    is_in_battle = False
    field_data_addr = 0
    party_data_addr = 0
    pointer_addr = dme.read_word(0x806288C4)
    if pointer_addr >= 0x80000000 and pointer_addr < 0x817fffff:
        pointer_addr = dme.read_word(dme.read_word(pointer_addr + 0x14) + 0x1c)
        if pointer_addr >= 0x90000000 and pointer_addr < 0x933fffff:
            field_data_addr = dme.read_word(pointer_addr + 0x30)
            party_data_addr = dme.read_word(pointer_addr + 0x68)
            is_in_battle = bool(
                field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
                and dme.read_byte(field_data_addr) > 0x0
            )
    if (
        dme.read_word(0x806288C4) != 0
        and field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
        and party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff
        and is_in_battle
        and int(ctx.damage_points) > 0
        and dme.read_word(field_data_addr + 0x8) != 0x2b
    ):
        damage = int(ctx.damage_points)
        # Check if player is in a Single Battle or Double Battle.
        battle_style = (dme.read_word(pointer_addr + 0x2c) >> 1) & 1
        ctx.can_send_damagelink = False
        if battle_style == 0:
            pkmn_field_idx = 0
        else:
            pkmn_field_idx = random.randint(0,1) * 2
            pkmn_hp = dme.read_word(field_data_addr + 0x2d8c + 0xc0 * pkmn_field_idx)
            if pkmn_hp <= 0 and pkmn_field_idx == 0:
                pkmn_field_idx = 2
            elif pkmn_hp <= 0 and pkmn_field_idx == 2:
                pkmn_field_idx = 0
        pkmn_party_idx = dme.read_byte(field_data_addr + 0x219c + pkmn_field_idx)
        pkmn_party_data = party_data_addr + pkmn_party_idx * 0xa4 + 0x8
        pkmn_offset = 0xc0 * pkmn_field_idx
        # Deal the damage.
        pkmn_hp = dme.read_word(field_data_addr + 0x2d8c + pkmn_offset)
        pkmn_hp = max(pkmn_hp - damage, 0)
        if len(ctx.pkmn_hp) > pkmn_party_idx:
            ctx.pkmn_hp[pkmn_party_idx] = pkmn_hp
        dme.write_word(field_data_addr + 0x2d8c + pkmn_offset, pkmn_hp)
        write_short(pkmn_party_data + 0x8e, pkmn_hp)
        if battle_style == 1:
            pkmn_name = dme.read_bytes(field_data_addr + pkmn_offset + 0x2d76, 22)
            pkmn_name = decode_text(pkmn_name, 11)
            logger.info(f"DamageLink: {pkmn_name} took {damage} damage!")
        if pkmn_hp <= 0:
            pkmn_field_moves = dme.read_bytes(field_data_addr + 0x2d4c + pkmn_offset, 8)
            pkmn_field_pp = dme.read_word(field_data_addr + 0x2d6c + pkmn_offset)
            pkmn = dme.read_bytes(pkmn_party_data, PKMN_SIZE)
            # Set Pokémon's Moves to Splash if they'll faint (Prevents them from doing anything this turn)
            write_short(field_data_addr + 0x2d4c + pkmn_offset, 0x96)
            write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x2, 0x96)
            write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x4, 0x96)
            write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x6, 0x96)
            # Set Pokémon's Moves' PP to 1 if they'll faint (Prevents them from using Struggle instead of Splash)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset, 1)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x1, 1)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x2, 1)
            dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x3, 1)
            # Wait for turn to start.
            while (
                dme.read_byte(field_data_addr) < 0xd
                or dme.read_byte(field_data_addr + 0x1) < 0xd
                or (
                    battle_style == 1
                    and (
                        dme.read_byte(field_data_addr + 0x2) < 0xd
                        or dme.read_byte(field_data_addr + 0x3) < 0xd
                    )
                )
            ) and dme.read_word(field_data_addr + 0x8) != 0x2b:
                await asyncio.sleep(0.01)
            # Wait for turn to end.
            while (
                dme.read_byte(field_data_addr) >= 0xa
                and (
                    battle_style == 0
                    or dme.read_byte(field_data_addr + 0x2) >= 0xa
                )
            ) and dme.read_word(field_data_addr + 0x8) != 0x2b:
                await asyncio.sleep(0.01)
            # Reset Changes.
            dme.write_bytes(pkmn_party_data, pkmn)
            if dme.read_byte(field_data_addr + 0x219c + pkmn_field_idx) == pkmn_party_idx:
                dme.write_bytes(field_data_addr + 0x2d4c + pkmn_offset, pkmn_field_moves)
                dme.write_word(field_data_addr + 0x2d6c + pkmn_offset, pkmn_field_pp)
        ctx.can_send_damagelink = True
        ctx.damage_points -= float(damage)
    elif (
        not (field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff)
        and not (party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff)
    ):
        ctx.damage_points = 0


def find_save_file_address():
    """
    Finds the starting address of the current profile in memory.
    """
    save_file = dme.read_word(SAVE_FILE_FIND_ADDR)
    return (
        save_file + dme.read_byte(save_file + SAVE_SLOT_CURRENT) * SAVE_SLOT_OFFSET + SAVE_SLOT_START
    )


def _give_item(ctx: PBRContext, item_name: str, index: int) -> bool:
    """
    Give an item to the player in-game.

    :param ctx: Pokémon Battle Revolution client context.
    :param item_name: Name of the item to give.
    :return: Whether the item was successfully given.
    """
    if not check_correct_save(ctx):
        return False

    save_file_address = find_save_file_address()

    match ITEM_TABLE[item_name].group:
        case "Colosseums":
            colo_flag_value = read_short(save_file_address + COLOSSEUMS_BITFIELD)
            write_short(save_file_address + COLOSSEUMS_BITFIELD, colo_flag_value | (0x1 << ITEM_TABLE[item_name].values[0]))
            return True
        case "Rental Passes":
            rental_pass_value = dme.read_byte(save_file_address + ITEM_TABLE[item_name].values[0])
            dme.write_byte(save_file_address + ITEM_TABLE[item_name].values[0],
                           rental_pass_value | 0x10)
            unlocked_rental_passes = dme.read_byte(save_file_address + PASS_UNLOCK_BITFIELD)
            dme.write_byte(save_file_address + PASS_UNLOCK_BITFIELD,
                           unlocked_rental_passes | (0x1 << ITEM_TABLE[item_name].values[1]))
            return True
        case "Poké Coupons":
            poke_coupons_value = int.from_bytes(dme.read_bytes(save_file_address + POKE_COUPONS, 3))
            poke_coupons_value = min(poke_coupons_value + ITEM_TABLE[item_name].values[0], 0xF423F)
            dme.write_bytes(save_file_address + POKE_COUPONS, poke_coupons_value.to_bytes(3, byteorder="big"))
            return True
        case "Macguffin":
            current_badge_count = dme.read_byte(save_file_address + BADGE_COUNT)
            # The player should never need more than 255 badges to goal, so getting past that number is unecessary.
            if current_badge_count < 0xFF:
                current_badge_count += 0x1
                dme.write_byte(save_file_address + BADGE_COUNT, current_badge_count)
            return True
        case "Pokémon":
            expected_idx = read_short(save_file_address + PKMN_EXPECTED_IDX_OFFSET)
            if index > expected_idx and index not in ctx.pkmn_queue_idxs:
                pkmn_queue_key = AP_PKMN_QUEUE_KEY % ctx.slot
                pkmn_queue_idxs_key = AP_PKMN_QUEUE_IDXS_KEY % ctx.slot
                ctx.pkmn_queue.append(item_name)
                ctx.pkmn_queue_idxs.append(index)
                Utils.async_start(ctx.update_server_variable(pkmn_queue_key, ctx.pkmn_queue))
                Utils.async_start(ctx.update_server_variable(pkmn_queue_idxs_key, ctx.pkmn_queue_idxs))
            return True
        case _:
            if index not in ctx.battle_item_queue_idxs:
                item_queue_key = AP_ITEM_QUEUE_KEY % ctx.slot
                item_queue_idxs_key = AP_ITEM_QUEUE_IDXS_KEY % ctx.slot
                ctx.battle_item_queue.append(item_name)
                ctx.battle_item_queue_idxs.append(index)
                Utils.async_start(ctx.update_server_variable(item_queue_key, ctx.battle_item_queue))
                Utils.async_start(ctx.update_server_variable(item_queue_idxs_key, ctx.battle_item_queue_idxs))
            return True
    # If unable to place the item in the array, return `False`.
    return False


async def give_items(ctx: PBRContext) -> None:
    """
    Give the player all outstanding items they have yet to receive.

    :param ctx: Pokémon Battle Revolution client context.
    """
    if check_correct_save(ctx):
        save_file_address = find_save_file_address()

        # Read the expected index of the player, which is the index of the next item they're expecting to receive.
        # The expected index starts at 0 for a fresh save file.
        expected_idx = read_short(save_file_address + EXPECTED_INDEX_OFFSET)

        # Check if there are new items.
        received_items = ctx.items_received
        if len(received_items) <= expected_idx:
            # There are no new items.
            return

        # Loop through items to give.
        # Give the player all items at an index greater than or equal to the expected index.
        for idx, item in enumerate(received_items[expected_idx:], start=expected_idx):
            # Attempt to give the item and increment the expected index.
            while not _give_item(ctx, LOOKUP_ID_TO_NAME[item.item], idx):
                await asyncio.sleep(0.01)

            # Increment the expected index.
            write_short(save_file_address + EXPECTED_INDEX_OFFSET, idx + 1)


async def battle_item_queue(ctx: PBRContext) -> None:
    """
    A queue for items that can only be received mid-battle.

    :param ctx: Pokémon Battle Revolution client context.  
    """
    if not check_correct_save(ctx):
        return
    is_in_battle = False
    field_data_addr = 0
    party_data_addr = 0
    pointer_addr = dme.read_word(0x806288C4)
    if pointer_addr >= 0x80000000 and pointer_addr < 0x817fffff:
        pointer_addr = dme.read_word(dme.read_word(pointer_addr + 0x14) + 0x1c)
        if pointer_addr >= 0x90000000 and pointer_addr < 0x933fffff:
            field_data_addr = dme.read_word(pointer_addr + 0x30)
            party_data_addr = dme.read_word(pointer_addr + 0x68)
            is_in_battle = bool(
                field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
                and dme.read_byte(field_data_addr) > 0x0
            )
    if (
        dme.read_word(0x806288C4) != 0
        and field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
        and party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff
        and is_in_battle
        and len(ctx.battle_item_queue) > 0
        and dme.read_word(field_data_addr + 0x8) != 0x2b
    ):
        item = ctx.battle_item_queue[0]
        field_data_addr = dme.read_word(pointer_addr + 0x30)
        battle_style = (dme.read_word(pointer_addr + 0x2c) >> 1) & 1
        party_data_addr = dme.read_word(pointer_addr + 0x68)
        if battle_style == 0:
            pkmn_field_idx = 0
        else:
            pkmn_field_idx = random.randint(0,1) * 2
            pkmn_hp = dme.read_word(field_data_addr + 0x2d8c + 0xc0 * pkmn_field_idx)
            if pkmn_hp <= 0 and pkmn_field_idx == 0:
                pkmn_field_idx = 2
            elif pkmn_hp <= 0 and pkmn_field_idx == 2:
                pkmn_field_idx = 0
        pkmn_party_idx = dme.read_byte(field_data_addr + 0x219c + pkmn_field_idx)
        pkmn_offset = 0xc0 * pkmn_field_idx
        pkmn_field_data = field_data_addr + pkmn_offset
        pkmn_party_data = party_data_addr + pkmn_party_idx * 0xa4 + 0x8
        pkmn_nickname = decode_text(dme.read_bytes(field_data_addr + pkmn_offset + 0x2d76, 22), 11)
        use_up_item = True
        item_data = ITEM_TABLE[item]
        match item_data.group:
            case "Heals":
                pkmn_hp = dme.read_word(field_data_addr + pkmn_offset + 0x2d8c)
                if pkmn_hp > 0:
                    pkmn_max_hp = dme.read_word(pkmn_field_data + 0x2d90)
                    if pkmn_hp >= pkmn_max_hp:
                        use_up_item = False
                    else:
                        pkmn_hp = min(pkmn_hp + item_data.values[0], pkmn_max_hp)
                        dme.write_word(pkmn_field_data + 0x2d8c, pkmn_hp)
                        write_short(pkmn_party_data + 0x8e, pkmn_hp)
                        logger.info(f"{item} was used! {pkmn_nickname} was healed to {pkmn_hp} HP!")
                else:
                    use_up_item = False
            case "Stat Changes":
                stat_addr = pkmn_field_data + 0x2d58 + item_data.values[0]
                current_stat_mod = dme.read_byte(stat_addr)
                new_stat_mod = max(min(current_stat_mod + item_data.values[1], 0xc), 0)
                if current_stat_mod == new_stat_mod:
                    use_up_item = False
                else:
                    dme.write_byte(stat_addr, new_stat_mod)
                    if "Trap" in item:
                        stat = item.removesuffix(" Drop Trap")
                        logger.info(f"{item} procced! {pkmn_nickname}'s {stat} stat modifier was lowered to {new_stat_mod - 6}!")
                    else:
                        stat = item.removeprefix("X ")
                        logger.info(f"{item} was used! {pkmn_nickname}'s {stat} stat modifier was raised to {new_stat_mod - 6}!")
            case "Perfect Points":
                perfect_points_addr = dme.read_word(dme.read_word(0x806257f8) + 0x30) + 0x1a
                current_perfect_points = dme.read_byte(perfect_points_addr)
                if current_perfect_points >= 0xff:
                    use_up_item = False
                else:
                    new_perfect_points = min(current_perfect_points + item_data.values[0], 0xff)
                    dme.write_byte(perfect_points_addr, new_perfect_points)
                    logger.info(f"Perfect Point count was raised from {current_perfect_points} to {new_perfect_points}!")
            case "Status Conditions":
                if item == "Sleep Trap":
                    status = random.randint(2,5)
                else:
                    status = 0x1 << item_data.values[0]
                dme.write_byte(pkmn_field_data + 0x2daf, status)
                dme.write_byte(pkmn_party_data + 0x8b, status)
                logger.info(f"{item} procced! {pkmn_nickname} was hit by the trap!")
            case "Move Changes":
                # Wait until Player is not in the switch Pokémon menu or has already chosen an action.
                while (
                    dme.read_byte(field_data_addr + pkmn_field_idx) >= 0x9
                ):
                    await asyncio.sleep(0.01)
                # Grab Pokémon's data to revert changes at the end of the turn.
                volatile_statuses = dme.read_word(field_data_addr + 0x2db0 + pkmn_offset)
                pkmn_field_moves = dme.read_bytes(field_data_addr + 0x2d4c + pkmn_offset, 8)
                pkmn_field_pp = dme.read_word(field_data_addr + 0x2d6c + pkmn_offset)
                pkmn = dme.read_bytes(pkmn_party_data, PKMN_SIZE)
                # Trap Pokémon in the field, to prevent switching out and nullifying the trap.
                is_already_trapped = bool((volatile_statuses >> 26) & 0x1)
                if not is_already_trapped:
                    dme.write_word(field_data_addr + 0x2db0 + pkmn_offset, volatile_statuses | (0x1 << 26))
                write_short(field_data_addr + 0x2d4c + pkmn_offset, item_data.values[0])
                write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x2, item_data.values[0])
                write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x4, item_data.values[0])
                write_short(field_data_addr + 0x2d4c + pkmn_offset + 0x6, item_data.values[0])
                dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset, item_data.values[1])
                dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x1, item_data.values[1])
                dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x2, item_data.values[1])
                dme.write_byte(field_data_addr + 0x2d6c + pkmn_offset + 0x3, item_data.values[1])
                logger.info(f"{item} procced! {pkmn_nickname} was hit by the trap!")
                # Wait for turn to start.
                while (
                    dme.read_byte(field_data_addr) < 0xd
                    or dme.read_byte(field_data_addr + 0x1) < 0xd
                    or (
                        battle_style == 1
                        and (
                            dme.read_byte(field_data_addr + 0x2) < 0xd
                            or dme.read_byte(field_data_addr + 0x3) < 0xd
                        )
                    )
                ) and dme.read_word(field_data_addr + 0x8) != 0x2b:
                    await asyncio.sleep(0.01)
                # Wait for turn to end.
                while (
                    dme.read_byte(field_data_addr) >= 0xa
                    and (
                        battle_style == 0
                        or (
                            dme.read_byte(field_data_addr + 0x2) >= 0xa
                        )
                    )
                ) and dme.read_word(field_data_addr + 0x8) != 0x2b:
                    await asyncio.sleep(0.01)
                # Reset Changes.
                dme.write_bytes(pkmn_party_data, pkmn)
                if dme.read_byte(field_data_addr + 0x219c + pkmn_field_idx) == pkmn_party_idx:
                    dme.write_bytes(field_data_addr + 0x2d4c + pkmn_offset, pkmn_field_moves)
                    dme.write_word(field_data_addr + 0x2d6c + pkmn_offset, pkmn_field_pp)
                    if not is_already_trapped:
                        volatile_statuses = dme.read_word(field_data_addr + 0x2db0 + pkmn_offset)
                        volatile_statuses = volatile_statuses & 0xfbffffff
                        dme.write_word(field_data_addr + 0x2db0 + pkmn_offset, volatile_statuses)
        if not use_up_item:
            ctx.battle_item_queue.append(item)
            ctx.battle_item_queue_idxs.append(ctx.battle_item_queue_idxs[0])
        ctx.battle_item_queue.pop(0)
        ctx.battle_item_queue_idxs.pop(0)
        item_queue_key = AP_ITEM_QUEUE_KEY % ctx.slot
        item_queue_idxs_key = AP_ITEM_QUEUE_IDXS_KEY % ctx.slot
        Utils.async_start(ctx.update_server_variable(item_queue_key, ctx.battle_item_queue))
        Utils.async_start(ctx.update_server_variable(item_queue_idxs_key, ctx.battle_item_queue_idxs))


async def pkmn_queue(ctx: PBRContext) -> None:
    """
    A queue for Pokémon received through items in the multiworld.

    :param ctx: Pokémon Battle Revolution client context.
    """
    if not check_correct_save(ctx) or len(ctx.pkmn_queue) == 0:
        return
    save_file_address = find_save_file_address()
    box_idx = 0
    slot_idx = 0
    pkmn_slot_offset = 0
    while box_idx < 18:
        pkmn_slot_offset = 0x5f8 + PKMN_BOX_SIZE * box_idx + PKMN_SIZE * slot_idx
        if int.from_bytes(dme.read_bytes(save_file_address + pkmn_slot_offset, PKMN_SIZE), byteorder="big") == 0:
            break
        else:
            pkmn_slot_offset = 0
            slot_idx += 1
            if slot_idx > 29:
                box_idx += 1
                slot_idx = 0
    if pkmn_slot_offset == 0:
        # All boxes are full.
        return
    pkmn_idx = 0
    if len(ctx.pkmn_queue_idxs) > 1:
        for i in range(1,len(ctx.pkmn_queue_idxs)):
            if ctx.pkmn_queue_idxs[i] < ctx.pkmn_queue_idxs[pkmn_idx]:
                pkmn_idx = i
    if ctx.pkmn_queue[pkmn_idx] == "Deoxys":
        species = mon_to_id["Deoxys-Normal"]
    elif ctx.pkmn_queue[pkmn_idx] == "Wormadam":
        species = mon_to_id["Wormadam-Plant"]
    else:
        species = mon_to_id[ctx.pkmn_queue[pkmn_idx]]
    pkmn_data = ctx.slot_data["pokemon_data"][species]
    if pkmn_data == {}:
        logger.info(f"Error: No set available for {ctx.pkmn_queue[pkmn_idx]}. You should only be able to see this if you get Pokémon using the cheat console.")
        write_short(save_file_address + PKMN_EXPECTED_IDX_OFFSET, ctx.pkmn_queue_idxs[0])
        pkmn_queue_key = AP_PKMN_QUEUE_KEY % ctx.slot
        pkmn_queue_idxs_key = AP_PKMN_QUEUE_IDXS_KEY % ctx.slot
        ctx.pkmn_queue.pop(pkmn_idx)
        ctx.pkmn_queue_idxs.pop(pkmn_idx)
        Utils.async_start(ctx.update_server_variable(pkmn_queue_key, ctx.pkmn_queue))
        Utils.async_start(ctx.update_server_variable(pkmn_queue_idxs_key, ctx.pkmn_queue_idxs))
        return
    tid = dme.read_byte(save_file_address + 0x124E7) << 8
    tid += dme.read_byte(save_file_address + 0x124E0)
    sid = read_short(save_file_address + 0x124E5)
    if id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "medium fast":
        exp = pkmn_data["lvl"] ** 3
    elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "erratic":
        if pkmn_data["lvl"] < 50:
            exp = int(pkmn_data["lvl"] ** 3 * (100 - pkmn_data["lvl"]) // 50)
        elif pkmn_data["lvl"] < 68:
            exp = int(pkmn_data["lvl"] ** 3 * (150 - pkmn_data["lvl"]) // 100)
        elif pkmn_data["lvl"] < 98:
            exp = int(pkmn_data["lvl"] ** 3 * ((1911 - 10 * pkmn_data["lvl"]) // 3) // 500)
        else: # elif pkmn_data["lvl"] <= 100:
            exp = int(pkmn_data["lvl"] ** 3 * (160 - pkmn_data["lvl"]) // 100)
    elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "fluctuating":
        if pkmn_data["lvl"] < 15:
            exp = int(pkmn_data["lvl"] ** 3 * (((pkmn_data["lvl"] + 1) // 3) + 24) // 50)
        elif pkmn_data["lvl"] < 36:
            exp = int(pkmn_data["lvl"] ** 3 * (pkmn_data["lvl"] + 14) // 50)
        else: # elif pkmn_data["lvl"] <= 100:
            exp = int(pkmn_data["lvl"] ** 3 * ((pkmn_data["lvl"] // 2) + 32) // 50)
    elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "medium slow":
        exp = int(6/5 * (pkmn_data["lvl"] ** 3) - 15*(pkmn_data["lvl"] ** 2) + 100*pkmn_data["lvl"] - 140)
    elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "fast":
        exp = int(4*(pkmn_data["lvl"] ** 3) // 5)
    else: # elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "slow":
        exp = int(5*(pkmn_data["lvl"] ** 3) // 4)
    flagsB = 0x1 << 15 # Fateful Encounter Flag.
    flagsB += pid_to_gender_for_species(pkmn_data["pid"], species) << 13
    flagsB += pkmn_data["form"] << 8
    date = time.localtime(time.time())
    # I know, I could just do [2:4] and it'd work just fine, but I'll be damned if I'm not accounting
    # for the miniscule chance that someone plays this in a year with 5 digits or more. (also doing this is really funny).
    year_length = len(str(date.tm_year))
    met_year = int(str(date.tm_year)[year_length - 2:year_length])
    pkmn = Gen4Pokemon(
        personality_value=pkmn_data["pid"],

        # Block A
        species=species,
        held_item=pkmn_data["item"],
        sid=sid,
        tid=tid,
        experience=exp,
        friendship=pkmn_data["friendship"],
        ability=pid_to_ability_for_species(pkmn_data["pid"], species),
        language=2, # English
        hp_ev=pkmn_data["hp_ev"],
        atk_ev=pkmn_data["atk_ev"],
        def_ev=pkmn_data["def_ev"],
        spe_ev=pkmn_data["spe_ev"],
        spa_ev=pkmn_data["spa_ev"],
        spd_ev=pkmn_data["spd_ev"],

        # Block B
        move1=pkmn_data["moves"][0],
        move2=pkmn_data["moves"][1],
        move3=pkmn_data["moves"][2],
        move4=pkmn_data["moves"][3],
        # Note: May need to change this if we add PP Ups.
        move1_pp=move_data[pkmn_data["moves"][0]]["pp"],
        move2_pp=move_data[pkmn_data["moves"][1]]["pp"],
        move3_pp=move_data[pkmn_data["moves"][2]]["pp"],
        move4_pp=move_data[pkmn_data["moves"][3]]["pp"],
        ivs=pkmn_data["ivs"],
        flagsB=flagsB,

        # Block C
        nickname=pkmn_data["name"],
        game_of_origin=0x10, # Battle Revolution

        # Block D
        # Maybe make this the player's in-game name, or the sender of the mon? There's potential for other options.
        trainer_name="ARCHI",
        met_year=met_year,
        met_month=date.tm_mon,
        met_day=date.tm_mday,
        dp_met_loc=0x0BBA, # Faraway Place
        pokeball=pkmn_data["pokeball"],
        met_level=pkmn_data["lvl"] << 1, # OT Gender is also included, may want to do something about it.
    )
    dme.write_bytes(save_file_address + pkmn_slot_offset, pkmn.build_binary())
    write_short(save_file_address + PKMN_EXPECTED_IDX_OFFSET, ctx.pkmn_queue_idxs[0])
    pkmn_queue_key = AP_PKMN_QUEUE_KEY % ctx.slot
    pkmn_queue_idxs_key = AP_PKMN_QUEUE_IDXS_KEY % ctx.slot
    ctx.pkmn_queue.pop(pkmn_idx)
    ctx.pkmn_queue_idxs.pop(pkmn_idx)
    Utils.async_start(ctx.update_server_variable(pkmn_queue_key, ctx.pkmn_queue))
    Utils.async_start(ctx.update_server_variable(pkmn_queue_idxs_key, ctx.pkmn_queue_idxs))


async def check_locations(ctx: PBRContext) -> None:
    """
    Iterate through all locations and check whether the player has checked each location.

    Update the server with all newly checked locations since the last update. If the player has completed the goal,
    notify the server.

    :param ctx: Pokémon Battle Revolution client context.
    """
    if check_correct_save(ctx):
        save_file_address = find_save_file_address()

        # Loop through all locations to see if each has been checked.
        for location, data in LOCATION_TABLE.items():
            checked = False
            check_value = dme.read_byte(save_file_address + data.offset)
            if data.bit == None:
                if check_value > 0x0:
                    checked = True
            else:
                if bool((check_value >> data.bit) & 1):
                    checked = True

            if checked:
                if data.code == None:
                    if not ctx.finished_game:
                        await ctx.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])
                        ctx.finished_game = True
                else:
                    ctx.locations_checked.add(data.code)

        # Send the list of newly-checked locations to the server.
        locations_checked = ctx.locations_checked.difference(ctx.checked_locations)
        if locations_checked:
            await ctx.send_msgs([{"cmd": "LocationChecks", "locations": locations_checked}])


async def check_stargazer_unlock(ctx: PBRContext) -> None:
    """
    Checks if the condition to unlock Stargazer Colosseum has been met.
    """
    if check_correct_save(ctx):
        save_file_address = find_save_file_address()
        colo_flag_value = read_short(save_file_address + COLOSSEUMS_BITFIELD)
        badge_hunt_req = False
        colosseum_clear_req = False

        if not bool((colo_flag_value >> 13) & 1):
            if ctx.slot_data["goal_unlock_method"] != 1:
                current_badge_count = dme.read_byte(save_file_address + BADGE_COUNT)
                if current_badge_count >= ctx.slot_data["required_badge_amount"]:
                    badge_hunt_req = True
            else:
                badge_hunt_req = True

            if ctx.slot_data["goal_unlock_method"] != 0:
                for location, data in LOCATION_TABLE.items():
                    if data.group == "Colosseum Clears":
                        colosseum_clears_value = dme.read_byte(save_file_address + data.offset)
                        if colosseum_clears_value > 0x0 and data.region not in ctx.colosseums_cleared:
                            ctx.colosseums_cleared.append(data.region)
                            key = AP_COLOSSEUMS_CLEARED_KEY % ctx.slot
                            Utils.async_start(ctx.update_server_variable(key, ctx.colosseums_cleared))
                if len(ctx.colosseums_cleared) >= ctx.slot_data["colosseum_clear_count"]:
                    colosseum_clear_req = True
            else:
                colosseum_clear_req = True
                
            if badge_hunt_req and colosseum_clear_req:
                logger.info("Goal condition has been met! Stargazer Colosseum was unlocked!")
                write_short(save_file_address + COLOSSEUMS_BITFIELD, colo_flag_value | 0x2000)


async def check_death(ctx: PBRContext) -> None:
    """
    Check for if a Death Link should be sent.
    """
    if not check_correct_save(ctx):
        return
    is_in_battle = False
    field_data_addr = 0
    party_data_addr = 0
    pointer_addr = dme.read_word(0x806288C4)
    if pointer_addr >= 0x80000000 and pointer_addr < 0x817fffff:
        pointer_addr = dme.read_word(dme.read_word(pointer_addr + 0x14) + 0x1c)
        if pointer_addr >= 0x90000000 and pointer_addr < 0x933fffff:
            field_data_addr = dme.read_word(pointer_addr + 0x30)
            party_data_addr = dme.read_word(pointer_addr + 0x68)
            is_in_battle = bool(
                field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
                and dme.read_byte(field_data_addr) > 0x0
            )
    if (
        dme.read_word(0x806288C4) != 0
        and field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
        and party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff
        and is_in_battle
    ):
        battle_lost = bool(
            (dme.read_byte(pointer_addr + 0x23e4) >> 1) & 0x1
        )
        party_size = dme.read_word(party_data_addr + 0x4)
        pokemon_alive = 0
        for i in range(party_size):
            pokemon_data_addr = party_data_addr + i * 0xa4 + 0x8
            pokemon_hp = read_short(pokemon_data_addr + 0x8e)
            if pokemon_hp > 0x0:
                pokemon_alive += 1
        if battle_lost and pokemon_alive > 0 and not ctx.has_send_death and time.time() >= ctx.last_death_link + 3:
            ctx.has_send_death = True
            await ctx.send_death(ctx.player_names[ctx.slot] + " gave up on the battle!")
        if ctx.death_link_mode == 0:
            if battle_lost and pokemon_alive <= 0 and not ctx.has_send_death and time.time() >= ctx.last_death_link + 3:
                ctx.has_send_death = True
                await ctx.send_death(ctx.player_names[ctx.slot] + " lost the battle!")
            elif not battle_lost and dme.read_word(field_data_addr + 0x8) != 0x2b:
                ctx.has_send_death = False
        else:
            if time.time() >= ctx.last_death_link + 0.5:
                if ctx.has_got_pkmn_faint_data:
                    pokemon_data_addr = party_data_addr + ctx.deathlink_pkmn_idx * 0xa4 + 0x8
                    new_pkmn_hp = read_short(pokemon_data_addr + 0x8e)
                    if new_pkmn_hp <= 0 and not ctx.pkmn_faint_status[ctx.deathlink_pkmn_idx]:
                        pkmn = Gen4Pokemon.create_from_binary(dme.read_bytes(pokemon_data_addr, PKMN_SIZE))
                        ctx.pkmn_faint_status[ctx.deathlink_pkmn_idx] = True
                        await ctx.send_death(ctx.player_names[ctx.slot] + f"'s {pkmn.nickname} fainted!")
                    ctx.deathlink_pkmn_idx += 1
                    if ctx.deathlink_pkmn_idx >= party_size:
                        ctx.deathlink_pkmn_idx = 0
                else:
                    ctx.has_got_pkmn_faint_data = True
                    for i in range(0,party_size):
                        pokemon_data_addr = party_data_addr + i * 0xa4 + 0x8
                        ctx.pkmn_faint_status.append(bool(read_short(pokemon_data_addr + 0x8e) <= 0))
                    ctx.deathlink_pkmn_idx = 0
            if not battle_lost and dme.read_word(field_data_addr + 0x8) != 0x2b:
                ctx.has_send_death = False
    else:
        ctx.has_send_death = False
        ctx.has_got_pkmn_faint_data = False
        ctx.deathlink_pkmn_idx = 0
        ctx.pkmn_faint_status.clear()


async def check_damage(ctx: PBRContext) -> None:
    """
    Check for if Damage Links should be sent, and how much damage to send.
    """
    if not check_correct_save(ctx):
        return
    is_in_battle = False
    field_data_addr = 0
    party_data_addr = 0
    pointer_addr = dme.read_word(0x806288C4)
    if pointer_addr >= 0x80000000 and pointer_addr < 0x817fffff:
        pointer_addr = dme.read_word(dme.read_word(pointer_addr + 0x14) + 0x1c)
        if pointer_addr >= 0x90000000 and pointer_addr < 0x933fffff:
            field_data_addr = dme.read_word(pointer_addr + 0x30)
            party_data_addr = dme.read_word(pointer_addr + 0x68)
            is_in_battle = bool(
                field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
                and dme.read_byte(field_data_addr) > 0x0
            )
    if (
        dme.read_word(0x806288C4) != 0
        and field_data_addr >= 0x90000000 and field_data_addr < 0x933fffff
        and party_data_addr >= 0x90000000 and party_data_addr < 0x933fffff
        and is_in_battle
    ):
        if ctx.can_send_damagelink and time.time() >= ctx.last_damage_link + 0.5:
            party_size = dme.read_word(party_data_addr + 0x4)
            if ctx.has_got_pkmn_dmg_data:
                damage = 0
                pokemon_data_addr = party_data_addr + ctx.dmglink_pkmn_idx * 0xa4 + 0x8
                new_pkmn_hp = read_short(pokemon_data_addr + 0x8e)
                damage = max(ctx.pkmn_hp[ctx.dmglink_pkmn_idx] - new_pkmn_hp, 0)
                if damage > 0:
                    pkmn = Gen4Pokemon.create_from_binary(dme.read_bytes(pokemon_data_addr, PKMN_SIZE))
                    await ctx.send_damage(damage, f"{ctx.player_names[ctx.slot]}'s {pkmn.nickname} took {damage} damage!")
                ctx.pkmn_hp[ctx.dmglink_pkmn_idx] = new_pkmn_hp
                ctx.dmglink_pkmn_idx += 1
                if ctx.dmglink_pkmn_idx >= party_size:
                    ctx.dmglink_pkmn_idx = 0
            else:
                ctx.has_got_pkmn_dmg_data = True
                for i in range(0,party_size):
                    pokemon_data_addr = party_data_addr + i * 0xa4 + 0x8
                    ctx.pkmn_hp.append(read_short(pokemon_data_addr + 0x8e))
                ctx.dmglink_pkmn_idx = 0
    else:
        ctx.has_got_pkmn_dmg_data = False
        ctx.dmglink_pkmn_idx = 0
        ctx.pkmn_hp.clear()

async def wonder_trade_acquire(ctx: PBRContext, keep_trying: bool = False) -> Optional[dict]:
    """
    Acquires a lock on the `pokemon_wonder_trades_{ctx.team}` key in
    datastorage. Locking the key means you have exclusive access
    to modifying the value until you unlock it or the key expires (5
    seconds).

    If `keep_trying` is `True`, it will keep trying to acquire the lock
    until successful. Otherwise it will return `None` if it fails to
    acquire the lock.

    :return: Dict in the `pokemon_wonder_trades_{ctx.team}` key if successful,
    `None` otherwise.
    """
    while not ctx.exit_event.is_set():
        lock = int(time.time_ns() / 1000000)
        message_uuid = str(Utils.get_unique_identifier())
        await ctx.send_msgs([{
            "cmd": "Set",
            "key": f"pokemon_wonder_trades_{ctx.team}",
            "default": {"_lock": 0},
            "want_reply": True,
            "operations": [{"operation": "update", "value": {"_lock": lock}}],
            "uuid": message_uuid,
        }])

        ctx.wonder_trade_update_event.clear()
        try:
            await asyncio.wait_for(ctx.wonder_trade_update_event.wait(), 5)
        except asyncio.TimeoutError:
            if not keep_trying:
                return None
            continue

        import copy
        
        reply = copy.deepcopy(ctx.latest_wonder_trade_reply)

        # Make sure the most recently received update was triggered by our lock attempt
        if reply.get("uuid", None) != message_uuid:
            if not keep_trying:
                return None
            await asyncio.sleep(ctx.wonder_trade_cooldown)
            continue

        # Make sure the current value of the lock is what we set it to
        # (I think this should theoretically never run)
        if reply["value"]["_lock"] != lock:
            if not keep_trying:
                return None
            await asyncio.sleep(ctx.wonder_trade_cooldown)
            continue

        # Make sure that the lock value we replaced is at least 5 seconds old
        # If it was unlocked before our change, its value was 0 and it will look decades old
        if lock - reply["original_value"]["_lock"] < 5000:
            # Multiple clients trying to lock the key may get stuck in a loop of checking the lock
            # by trying to set it, which will extend its expiration. So if we see that the lock was
            # too new when we replaced it, we should wait for increasingly longer periods so that
            # eventually the lock will expire and a client will acquire it.
            ctx.wonder_trade_cooldown *= 2
            ctx.wonder_trade_cooldown += random.randrange(0, 500)

            if not keep_trying:
                ctx.wonder_trade_cooldown_timer = ctx.wonder_trade_cooldown
                return None
            await asyncio.sleep(ctx.wonder_trade_cooldown)
            continue

        # We have the lock, reset the cooldown and return
        ctx.wonder_trade_cooldown = 5000
        return reply

async def wonder_trade_send(ctx: PBRContext, data: str) -> None:
    """
    Sends a wonder trade pokemon to data storage.
    """
    reply = await wonder_trade_acquire(ctx, True)

    wonder_trade_slot = 0
    while str(wonder_trade_slot) in reply["value"]:
        wonder_trade_slot += 1

    save_file_address = find_save_file_address()
    tid = dme.read_byte(save_file_address + 0x124E7) << 8
    tid += dme.read_byte(save_file_address + 0x124E0)
    sid = read_short(save_file_address + 0x124E5)
    full_tid = (sid << 16) + tid

    await ctx.send_msgs([{
        "cmd": "Set",
        "key": f"pokemon_wonder_trades_{ctx.team}",
        "default": {"_lock": 0},
        "operations": [{"operation": "update", "value": {
            "_lock": 0,
            str(wonder_trade_slot): (full_tid, data),
        }}],
    }])

    return

async def wonder_trade_receive(ctx: PBRContext) -> Optional[str]:
    """
    Tries to pop a pokemon out of the wonder trades. Returns `None` if
    for some reason it can't immediately remove a compatible pokemon.
    """
    reply = await wonder_trade_acquire(ctx)

    if reply is None:
        return None

    save_file_address = find_save_file_address()
    tid = dme.read_byte(save_file_address + 0x124E7) << 8
    tid += dme.read_byte(save_file_address + 0x124E0)
    sid = read_short(save_file_address + 0x124E5)
    full_tid = (sid << 16) + tid

    candidate_slots = [
        int(slot)
        for slot in reply["value"]
        if slot != "_lock" \
            and reply["value"][slot][0] != full_tid \
            and json.loads(reply["value"][slot][1])["species"] <= 493
    ]

    if len(candidate_slots) == 0:
        await ctx.send_msgs([{
            "cmd": "Set",
            "key": f"pokemon_wonder_trades_{ctx.team}",
            "default": {"_lock": 0},
            "operations": [{"operation": "update", "value": {"_lock": 0}}],
        }])
        return None

    wonder_trade_slot = max(candidate_slots)

    await ctx.send_msgs([{
        "cmd": "Set",
        "key": f"pokemon_wonder_trades_{ctx.team}",
        "default": {"_lock": 0},
        "operations": [
            {"operation": "update", "value": {"_lock": 0}},
            {"operation": "pop", "value": str(wonder_trade_slot)},
        ]
    }])

    return reply["value"][str(wonder_trade_slot)][1]

def check_correct_save(ctx: PBRContext) -> bool:
    """
    Check if the currently loaded save file is the correct one for the current multiworld.

    :return: `True` if it's the correct save, otherwise `False`.
    """
    save_file_address = find_save_file_address()
    if check_ingame():
        save_check = int.from_bytes(dme.read_bytes(save_file_address + SAVE_SLOT_NAME, 26), byteorder="big")
        if save_check == 0:
            dme.write_bytes(save_file_address + SAVE_SLOT_NAME, ctx.username.encode('utf-8'))
            dme.write_bytes(save_file_address + SAVE_SEED, ctx.server_seed_name.encode('utf-8')[0:10])
            # Set player's DS Trainer ID and Secret ID
            tid_sid = random.randint(0x1, 0xFFFFFFFF)
            tid = tid_sid & 0xFFFF
            sid = (tid_sid >> 16) & 0xFFFF
            dme.write_byte(save_file_address + 0x124E7, (tid >> 8) & 0xFF)
            dme.write_byte(save_file_address + 0x124E0, tid & 0xFF)
            write_short(save_file_address + 0x124E5, sid)
            # Set DS Game Version
            version_byte = dme.read_byte(save_file_address + 0x1256F)
            dme.write_byte(save_file_address + 0x1256F, version_byte | (ctx.slot_data["ds_game_version"] * 4))
            # Set Box Names
            box_idx = 0
            while box_idx < 18:
                box_start_address = save_file_address + 0x582F4 + 0x28 * box_idx
                write_short(box_start_address, int.from_bytes("B".encode("utf-8"), byteorder="big"))
                write_short(box_start_address + 0x2, int.from_bytes("O".encode("utf-8"), byteorder="big"))
                write_short(box_start_address + 0x4, int.from_bytes("X".encode("utf-8"), byteorder="big"))
                write_short(box_start_address + 0x6, int.from_bytes(" ".encode("utf-8"), byteorder="big"))
                write_short(box_start_address + 0x8, int.from_bytes(str(box_idx + 1)[0:1].encode("utf-8"), byteorder="big"))
                if len(str(box_idx + 1)) > 1:
                    write_short(box_start_address + 0xA, int.from_bytes(str(box_idx + 1)[1:2].encode("utf-8"), byteorder="big"))
                box_idx += 1
            # Set Rental Pass Teams
            if ctx.slot_data["randomize_rental_pass_pokemon"]:
                rental_passes_offsets = [
                    CYNDY_PASS_OFFSET, NATE_PASS_OFFSET, TOMMY_PASS_OFFSET,
                    DAISY_PASS_OFFSET, JOEL_PASS_OFFSET, NATALIE_PASS_OFFSET
                ]
                rental_pass_teams = [
                    ctx.slot_data["cyndy_team"], ctx.slot_data["nate_team"], ctx.slot_data["tommy_team"],
                    ctx.slot_data["daisy_team"], ctx.slot_data["joel_team"], ctx.slot_data["natalie_team"]
                ]
                for rental_pass in range(6):
                    for mon in range(6):
                        pkmn_slot_offset = rental_passes_offsets[rental_pass] + BATTLE_PASS_PKMN_OFFSET + (PKMN_SIZE + 4) * mon
                        species = rental_pass_teams[rental_pass][mon][0]
                        pkmn_data = rental_pass_teams[rental_pass][mon][1]
                        tid = dme.read_byte(save_file_address + 0x124E7) << 8
                        tid += dme.read_byte(save_file_address + 0x124E0)
                        sid = read_short(save_file_address + 0x124E5)
                        if id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "medium fast":
                            exp = pkmn_data["lvl"] ** 3
                        elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "erratic":
                            if pkmn_data["lvl"] < 50:
                                exp = int(pkmn_data["lvl"] ** 3 * (100 - pkmn_data["lvl"]) // 50)
                            elif pkmn_data["lvl"] < 68:
                                exp = int(pkmn_data["lvl"] ** 3 * (150 - pkmn_data["lvl"]) // 100)
                            elif pkmn_data["lvl"] < 98:
                                exp = int(pkmn_data["lvl"] ** 3 * ((1911 - 10 * pkmn_data["lvl"]) // 3) // 500)
                            else: # elif pkmn_data["lvl"] <= 100:
                                exp = int(pkmn_data["lvl"] ** 3 * (160 - pkmn_data["lvl"]) // 100)
                        elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "fluctuating":
                            if pkmn_data["lvl"] < 15:
                                exp = int(pkmn_data["lvl"] ** 3 * (((pkmn_data["lvl"] + 1) // 3) + 24) // 50)
                            elif pkmn_data["lvl"] < 36:
                                exp = int(pkmn_data["lvl"] ** 3 * (pkmn_data["lvl"] + 14) // 50)
                            else: # elif pkmn_data["lvl"] <= 100:
                                exp = int(pkmn_data["lvl"] ** 3 * ((pkmn_data["lvl"] // 2) + 32) // 50)
                        elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "medium slow":
                            exp = int(6/5 * (pkmn_data["lvl"] ** 3) - 15*(pkmn_data["lvl"] ** 2) + 100*pkmn_data["lvl"] - 140)
                        elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "fast":
                            exp = int(4*(pkmn_data["lvl"] ** 3) // 5)
                        else: # elif id_to_exp_curve[pokemon_data[species]["exp_curve"]] == "slow":
                            exp = int(5*(pkmn_data["lvl"] ** 3) // 4)
                        flagsB = pid_to_gender_for_species(pkmn_data["pid"], species) << 13
                        flagsB += pkmn_data["form"] << 8
                        date = time.localtime(time.time())
                        # I know, I could just do [2:4] and it'd work just fine, but I'll be damned if I'm not accounting
                        # for the miniscule chance that someone plays this in a year with 5 digits or more. (also doing this is really funny).
                        year_length = len(str(date.tm_year))
                        met_year = int(str(date.tm_year)[year_length - 2:year_length])
                        pkmn = Gen4Pokemon(
                            personality_value=pkmn_data["pid"],
                        
                            # Block A
                            species=species,
                            held_item=pkmn_data["item"],
                            sid=sid,
                            tid=tid,
                            experience=exp,
                            friendship=pkmn_data["friendship"],
                            ability=pid_to_ability_for_species(pkmn_data["pid"], species),
                            language=2, # English
                            hp_ev=pkmn_data["hp_ev"],
                            atk_ev=pkmn_data["atk_ev"],
                            def_ev=pkmn_data["def_ev"],
                            spe_ev=pkmn_data["spe_ev"],
                            spa_ev=pkmn_data["spa_ev"],
                            spd_ev=pkmn_data["spd_ev"],
                        
                            # Block B
                            move1=pkmn_data["moves"][0],
                            move2=pkmn_data["moves"][1],
                            move3=pkmn_data["moves"][2],
                            move4=pkmn_data["moves"][3],
                            # Note: May need to change this if we add PP Ups.
                            move1_pp=move_data[pkmn_data["moves"][0]]["pp"],
                            move2_pp=move_data[pkmn_data["moves"][1]]["pp"],
                            move3_pp=move_data[pkmn_data["moves"][2]]["pp"],
                            move4_pp=move_data[pkmn_data["moves"][3]]["pp"],
                            ivs=pkmn_data["ivs"],
                            flagsB=flagsB,
                        
                            # Block C
                            nickname=pkmn_data["name"],
                            game_of_origin=0x10, # Battle Revolution
                        
                            # Block D
                            trainer_name="PKTOPIA",
                            met_year=met_year,
                            met_month=date.tm_mon,
                            met_day=date.tm_mday,
                            dp_met_loc=0x37, # Pal Park
                            pokeball=pkmn_data["pokeball"],
                            met_level=pkmn_data["lvl"] << 1,
                        )
                        dme.write_bytes(save_file_address + pkmn_slot_offset, pkmn.build_binary())
            if not ctx.correct_save:
                logger.info(CONNECTION_CONNECTED_SAVE_STATUS)
                ctx.correct_save = True
            return True
        else:
            save_name = read_string(save_file_address + SAVE_SLOT_NAME, 16)
            save_seed = read_string(save_file_address + SAVE_SEED, 10)
            if save_name == ctx.username and save_seed == ctx.server_seed_name[0:10]:
                if not ctx.correct_save:
                    logger.info(CONNECTION_CONNECTED_SAVE_STATUS)
                    ctx.correct_save = True
                return True
            logger.info(CONNECTION_REFUSED_SAVE_STATUS)
            ctx.correct_save = False
    # Return False if all other conditions are not met.
    return False


def check_ingame() -> bool:
    """
    Check if the player is currently in-game.

    :return: `True` if the player is in-game, otherwise `False`.
    """
    save_file_address = find_save_file_address()
    return (
        bool((dme.read_byte(save_file_address + 0x12565) >> 6) & 1) and
        read_string(save_file_address + AP_SAVE_CHECK, 4) == "APBR"
    )


async def dolphin_sync_task(ctx: PBRContext) -> None:
    """
    The task loop for managing the connection to Dolphin.

    While connected, read the emulator's memory to look for any relevant changes made by the player in the game.

    :param ctx: Pokémon Battle Revolution client context.
    """
    logger.info("Starting Dolphin connector. Use /dolphin for status information.")
    sleep_time = 0.0
    while not ctx.exit_event.is_set():
        if sleep_time > 0.0:
            try:
                # ctx.watcher_event gets set when receiving ReceivedItems or LocationInfo, or when shutting down.
                await asyncio.wait_for(ctx.watcher_event.wait(), sleep_time)
            except asyncio.TimeoutError:
                pass
            sleep_time = 0.0
        ctx.watcher_event.clear()

        try:
            if dme.is_hooked() and ctx.dolphin_status == CONNECTION_CONNECTED_STATUS:
                if not check_ingame():
                    sleep_time = 0.1
                    continue
                if ctx.slot is not None:
                    if check_correct_save(ctx):
                        if f"DeathLink{ctx.death_link_group}" in ctx.tags:
                            await give_death(ctx)
                            await check_death(ctx)
                        if f"SharedDamage{ctx.damage_link_group}" in ctx.tags:
                            await give_damage(ctx)
                            await check_damage(ctx)
                        await give_items(ctx)
                        await check_locations(ctx)
                        await check_stargazer_unlock(ctx)
                        await pkmn_queue(ctx)
                        await battle_item_queue(ctx)
                        if ctx.waiting_for_wonder_trade:
                            # Game is waiting on receiving a trade.
                            if ctx.wonder_trade_cooldown_timer <= 0 and f"pokemon_wonder_trades_{ctx.team}" in ctx.stored_data:
                                # See if there are any available trades that were not sent by this player. If so, try to receive one.
                                save_file_address = find_save_file_address()
                                tid = dme.read_byte(save_file_address + 0x124E7) << 8
                                tid += dme.read_byte(save_file_address + 0x124E0)
                                sid = read_short(save_file_address + 0x124E5)
                                full_tid = (sid << 16) + tid
                                if any(item[0] != full_tid
                                        for key, item in ctx.stored_data.get(f"pokemon_wonder_trades_{ctx.team}", {}).items()
                                        if key != "_lock" and json.loads(item[1])["species"] <= 493):
                                    ctx.queued_received_trade = await wonder_trade_receive(ctx)
                                    if ctx.queued_received_trade is None:
                                        ctx.wonder_trade_cooldown_timer = ctx.wonder_trade_cooldown
                                        ctx.wonder_trade_cooldown *= 2
                                        ctx.wonder_trade_cooldown += random.randrange(0, 500)
                                    else:
                                        ctx.wonder_trade_cooldown = 5000
                                        logger.info("A Pokémon has been gotten from Wonder Trade! Use /receive_wonder_trade to receive it!")
                                        ctx.waiting_for_wonder_trade = False
                                        waiting_for_trade_key = AP_WAITING_FOR_TRADE_KEY % ctx.slot
                                        queued_received_trade_key = AP_QUEUED_RECEIVED_TRADE_KEY % ctx.slot
                                        Utils.async_start(ctx.update_server_variable(waiting_for_trade_key, ctx.waiting_for_wonder_trade))
                                        Utils.async_start(ctx.update_server_variable(queued_received_trade_key, ctx.queued_received_trade))
                            else:
                                # Very approximate "time since last loop", but extra delay is fine for this
                                ctx.wonder_trade_cooldown_timer -= 500
                    else:
                        sleep_time = 5
                        continue
                #else:
                #    if not ctx.auth:
                #        ctx.auth = read_string(SLOT_NAME_ADDR, 16)
                #    if ctx.awaiting_rom:
                #        await ctx.server_auth()
                sleep_time = 0.1
            else:
                if ctx.dolphin_status == CONNECTION_CONNECTED_STATUS:
                    logger.info("Connection to Dolphin lost, reconnecting...")
                    ctx.dolphin_status = CONNECTION_LOST_STATUS
                logger.info("Attempting to connect to Dolphin...")
                dme.hook()
                if dme.is_hooked():
                    if dme.read_bytes(0x80000000, 6) != b"RPBE01":
                        logger.info(CONNECTION_REFUSED_GAME_STATUS)
                        ctx.dolphin_status = CONNECTION_REFUSED_GAME_STATUS
                        dme.un_hook()
                        sleep_time = 5
                    else:
                        logger.info(CONNECTION_CONNECTED_STATUS)
                        ctx.dolphin_status = CONNECTION_CONNECTED_STATUS
                        ctx.locations_checked = set()
                else:
                    logger.info("Connection to Dolphin failed, attempting again in 5 seconds...")
                    ctx.dolphin_status = CONNECTION_LOST_STATUS
                    await ctx.disconnect()
                    sleep_time = 5
                    continue
        except Exception:
            dme.un_hook()
            logger.info("Connection to Dolphin failed, attempting again in 5 seconds...")
            logger.error(traceback.format_exc())
            ctx.dolphin_status = CONNECTION_LOST_STATUS
            await ctx.disconnect()
            sleep_time = 5
            continue

def patch_iso(patch_file: str):
    try:
        Patch.create_rom_file(patch_file)
    except Exception as exc:
        logger.exception(exc)
        Utils.messagebox("Error Patching Game", str(exc), True)

def main(*args: str) -> None:
    """
    Run the main async loop for the Pokémon Battle Revolution client.

    :param *args: Command line arguments passed to the client.
    """
    parser = get_base_parser()
    parser.add_argument("patch_file", default="", type=str, nargs="?", help="Path to an Archipelago patch file")
    parsed_args = parser.parse_args(args)
    
    if parsed_args.patch_file != "":
        patch_iso(parsed_args.patch_file)

    Utils.init_logging("Pokémon Battle Revolution Client")
    
    async def _main(connect: Optional[str], password: Optional[str]) -> None:
        ctx = PBRContext(connect, password)
        ctx.server_task = asyncio.create_task(server_loop(ctx), name="ServerLoop")
        if tracker_loaded:
            ctx.run_generator()
        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()
        await asyncio.sleep(1)

        worlds_paths = [
            Path(Utils.local_path("worlds")),
            Path(Utils.local_path("custom_worlds")),
            Path(Utils.home_path("worlds")),
            Path(Utils.home_path("custom_worlds")),
        ]
        world_type = AutoWorldRegister.world_types["Pokémon Battle Revolution"]
        world_type_path = Path(world_type.__file__)
        for worlds_path in worlds_paths:
            if world_type_path.is_relative_to(worlds_path):
                if ".apworld" in str(world_type_path):
                    world_root = worlds_path / world_type_path.relative_to(worlds_path).parents[1]
                    data = world_root.read_bytes()
                    with zipfile.ZipFile(BytesIO(data), mode="r") as zf:
                        manifest = json.loads(zf.read("pokemon_revo/archipelago.json"))
                else:
                    world_root = worlds_path / world_type_path.relative_to(worlds_path).parents[0]
                    manifest_path = world_root / "archipelago.json"
                    with manifest_path.open("r", encoding="utf-8") as file:
                        manifest = json.load(file)
                break
        logger.info(f"Pokémon Battle Revolution APWorld Version: {manifest["world_version"]}")

        ctx.dolphin_sync_task = asyncio.create_task(dolphin_sync_task(ctx), name="DolphinSync")

        await ctx.exit_event.wait()
        # Wake the sync task, if it is currently sleeping, so it can start shutting down when it sees that the
        # exit_event is set.
        ctx.watcher_event.set()
        ctx.server_address = None

        await ctx.shutdown()

        if ctx.dolphin_sync_task:
            await ctx.dolphin_sync_task

    import colorama

    colorama.init()
    asyncio.run(_main(parsed_args.connect, parsed_args.password))
    colorama.deinit()
