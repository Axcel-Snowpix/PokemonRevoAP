from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict

import json

BLOCK_ORDERS: dict[int, str] = {
    0: "ABCD",
    1: "ABDC",
    2: "ACBD",
    3: "ACDB",
    4: "ADBC",
    5: "ADCB",
    6: "BACD",
    7: "BADC",
    8: "BCAD",
    9: "BCDA",
    10: "BDAC",
    11: "BDCA",
    12: "CABD",
    13: "CADB",
    14: "CBAD",
    15: "CBDA",
    16: "CDAB",
    17: "CDBA",
    18: "DABC",
    19: "DACB",
    20: "DBAC",
    21: "DBCA",
    22: "DCAB",
    23: "DCBA",
}

PBR_ENCODING: defaultdict[str, int] = defaultdict(lambda: 0x00E0, {
    "　": 0x0001,
    **{hiragana: 0x0002 + i for i, hiragana in enumerate("ぁあぃいぅうぇえぉおかがきぎくぐけげこごさざしじすずせぜそぞただちぢっつづてでと")},
    **{hiragana: 0x002A + i for i, hiragana in enumerate("どなにぬねのはばぱひびぴふぶぷへべぺほぼぽまみむめもゃやゅゆょよらりるれろわをん")},
    **{katakana: 0x0052 + i for i, katakana in enumerate("ァアィイゥウェエォオカガキギクグケゲコゴサザシジスズセゼソゾタダチヂッツヅテデト")},
    **{katakana: 0x007A + i for i, katakana in enumerate("ドナニヌネノハバパヒビピフブプヘベペホボポマミムメモャヤュユョヨラリルレロワヲン")},
    **{fullwidth_num: 0x00A2 + i for i, fullwidth_num in enumerate("０１２３４５６７８９")},
    **{fullwidth_capital: 0x00AC + i for i, fullwidth_capital in enumerate("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ")},
    **{fullwidth_lowercase: 0x00C6 + i for i, fullwidth_lowercase in enumerate("ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ")},
    **{fullwidth_symbol: 0x00E1 + i for i, fullwidth_symbol in enumerate("！？、。…・／「」『』（）♂♀-＋ー×÷＝～：；．，")},
    **{fullwidth_symbol: 0x00FA + i for i, fullwidth_symbol in enumerate("♠♣♥♦★◎○□△◇＠♪％☀☁☂☃")},
    **{japanese: 0x010B + i for i, japanese in enumerate("㌀㌁㌂㌃㌄㌅㌆円㌇㌈㌉㌊㌋㌌㌍㌎")},
    **{arrow: 0x011B + i for i, arrow in enumerate("←↑↓→▶")},
    "＆": 0x0120,
    **{str(num): 0x0121 + num for num in range(10)},
    **{capital: 0x012B + i for i, capital in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")},
    **{lowercase: 0x0145 + i for i, lowercase in enumerate("abcdefghijklmnopqrstuvwxyz")},
    **{special_capital: 0x15F + i for i, special_capital in enumerate("ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÕÖ㌦ØÙÚÛÜÝÞß")},
    **{special_lowercase: 0x17F + i for i, special_lowercase in enumerate("àáâãäåæçèéêëìíîïðñòóôõö㌧øùúûüýþÿ")},
    **{symbol: 0x019F + i for i, symbol in enumerate("ŒœŞşªº")},
    **{fraction: 0x01A5 + i for i, fraction in enumerate("¼½¾")},
    **{symbol: 0x01A8 + i for i, symbol in enumerate("$¡¿!?,.")},
    "㌏": 0x01AF,
    **{symbol: 0x01B0 + i for i, symbol in enumerate("･/‘'“”„«»()")},
    "㌨": 0x01BB,
    "㌩": 0x01BC,
    **{symbol: 0x01BD + i for i, symbol in enumerate("+-*#=&~:;")},
    **{japanese: 0x01C6 + i for i, japanese in enumerate("㌐㌑㌒㌓㌔㌕㌖㌗㌘㌙")},
    "@": 0x01D0,
    "㌚": 0x01D1,
    "%": 0x01D2,
    **{japanese: 0x01D3 + i for i, japanese in enumerate("㌛㌜㌝㌞㌟㌠㌡㌢㌣㌤㌥")},
    " ": 0x01DE,
    "²": 0x01DF,
    **{symbol: 0x01FE + i for i, symbol in enumerate("■▼▽")},
})

PBR_ENCODING_INVERSE: dict[int, str] = {value: key for key, value in PBR_ENCODING.items()}

BLOCK_SIZE = 0x20

@dataclass
class Gen4Pokemon:
    personality_value: int = 0 # int
    # 0-1: skip checksum
    #   2: bad egg
    #  13: pbr bad egg *(see note 1)
    flagsBase: int = 0 # half
    checksum: int = 0 # half

    # Block A
    species: int = 0 # half
    held_item: int = 0 # half
    sid: int = 0 # half
    tid: int = 0 # half
    experience: int = 0 # int
    friendship: int = 0 # byte
    ability: int = 0 # byte
    markings: int = 0 # byte
    language: int = 0 # byte
    hp_ev: int = 0 # byte
    atk_ev: int = 0 # byte
    def_ev: int = 0 # byte
    spe_ev: int = 0 # byte
    spa_ev: int = 0 # byte
    spd_ev: int = 0 # byte
    cool: int = 0 # byte
    beauty: int = 0 # byte
    cute: int = 0 # byte
    smart: int = 0 # byte
    tough: int = 0 # byte
    sheen: int = 0 # byte
    sinnoh_ribbons_1: int = 0 # int

    # Block B
    move1: int = 0 # half
    move2: int = 0 # half
    move3: int = 0 # half
    move4: int = 0 # half
    move1_pp: int = 0 # byte
    move2_pp: int = 0 # byte
    move3_pp: int = 0 # byte
    move4_pp: int = 0 # byte
    ppup_1: int = 0 # byte
    ppup_2: int = 0 # byte
    ppup_3: int = 0 # byte
    ppup_4: int = 0 # byte
    ivs: int = 0 # int, top two bits are flags
    hoenn_ribbons: int = 0 # int
    flagsB: int = 0 # half, fateful/gender/forme/shiny crown
    unusedB: int = 0 # half
    plat_egg_loc: int = 0 # half
    plat_met_loc: int = 0 # half

    # Block C
    nickname: str = "" # 10 halfs + 0xFFFF terminator
    unusedC1: int = 0 # byte
    game_of_origin: int = 0 # byte
    sinnoh_ribbons_2: int = 0 # int
    unusedC2: int = 0 # int

    # Block D
    trainer_name: str = "" # 16 bytes total including an FF terminator
    egg_year: int = 0 # byte
    egg_month: int = 0 # byte
    egg_day: int = 0 # byte
    met_year: int = 0 # byte
    met_month: int = 0 # byte
    met_day: int = 0 # byte
    dp_egg_loc: int = 0 # half
    dp_met_loc: int = 0 # half
    pokerus: int = 0 # byte
    pokeball: int = 0 # byte
    met_level: int = 0 # byte, top bit is OT gender
    encounter_type: int = 0 # byte
    hgss_pokeball: int = 0 # byte
    mood: int = 0 # byte

    def parse_a_block(self, data: bytes) -> None:
        self.species = int.from_bytes(data[0:2], byteorder="big")
        self.held_item = int.from_bytes(data[2:4], byteorder="big")
        self.sid = int.from_bytes(data[4:6], byteorder="big")
        self.tid = int.from_bytes(data[6:8], byteorder="big")
        self.experience = int.from_bytes(data[8:0xC], byteorder="big")
        self.friendship = data[0xC]
        self.ability = data[0xD]
        self.markings = data[0xE]
        self.language = data[0xF]
        self.hp_ev = data[0x10]
        self.atk_ev = data[0x11]
        self.def_ev = data[0x12]
        self.spe_ev = data[0x13]
        self.spa_ev = data[0x14]
        self.spd_ev = data[0x15]
        self.cool = data[0x16]
        self.beauty = data[0x17]
        self.cute = data[0x18]
        self.smart = data[0x19]
        self.tough = data[0x1A]
        self.sheen = data[0x1B]
        self.sinnoh_ribbons_1 = int.from_bytes(data[0x1C:0x20], byteorder="big")

    def build_a_block(self) -> bytes:
        output = bytearray()
        output.extend(self.species.to_bytes(2, byteorder="big"))
        output.extend(self.held_item.to_bytes(2, byteorder="big"))
        output.extend(self.sid.to_bytes(2, byteorder="big"))
        output.extend(self.tid.to_bytes(2, byteorder="big"))
        output.extend(self.experience.to_bytes(4, byteorder="big"))
        output.append(self.friendship)
        output.append(self.ability)
        output.append(self.markings)
        output.append(self.language)
        output.append(self.hp_ev)
        output.append(self.atk_ev)
        output.append(self.def_ev)
        output.append(self.spe_ev)
        output.append(self.spa_ev)
        output.append(self.spd_ev)
        output.append(self.cool)
        output.append(self.beauty)
        output.append(self.cute)
        output.append(self.smart)
        output.append(self.tough)
        output.append(self.sheen)
        output.extend(self.sinnoh_ribbons_1.to_bytes(4, byteorder="big"))

        return bytes(output)

    def parse_b_block(self, data: bytes) -> None:
        self.move1 = int.from_bytes(data[0x0:0x2], byteorder="big")
        self.move2 = int.from_bytes(data[0x2:0x4], byteorder="big")
        self.move3 = int.from_bytes(data[0x4:0x6], byteorder="big")
        self.move4 = int.from_bytes(data[0x6:0x8], byteorder="big")
        self.move1_pp = data[8]
        self.move2_pp = data[9]
        self.move3_pp = data[0xA]
        self.move4_pp = data[0xB]
        self.ppup_1 = data[0xC]
        self.ppup_2 = data[0xD]
        self.ppup_3 = data[0xE]
        self.ppup_4 = data[0xF]
        self.ivs = int.from_bytes(data[0x10:0x14], byteorder="big")
        self.hoenn_ribbons = int.from_bytes(data[0x14:0x18], byteorder="big")
        self.flagsB = int.from_bytes(data[0x18:0x1A], byteorder="big")
        self.unusedB = int.from_bytes(data[0x1A:0x1C], byteorder="big")
        self.plat_egg_loc = int.from_bytes(data[0x1C:0x1E], byteorder="big")
        self.plat_met_loc = int.from_bytes(data[0x1E:0x20], byteorder="big")

    def build_b_block(self) -> bytes:
        output = bytearray()
        output.extend(self.move1.to_bytes(2, byteorder="big"))
        output.extend(self.move2.to_bytes(2, byteorder="big"))
        output.extend(self.move3.to_bytes(2, byteorder="big"))
        output.extend(self.move4.to_bytes(2, byteorder="big"))
        output.append(self.move1_pp)
        output.append(self.move2_pp)
        output.append(self.move3_pp)
        output.append(self.move4_pp)
        output.append(self.ppup_1)
        output.append(self.ppup_2)
        output.append(self.ppup_3)
        output.append(self.ppup_4)
        output.extend(self.ivs.to_bytes(4, byteorder="big"))
        output.extend(self.hoenn_ribbons.to_bytes(4, byteorder="big"))
        output.extend(self.flagsB.to_bytes(2, byteorder="big"))
        output.extend(self.unusedB.to_bytes(2, byteorder="big"))
        output.extend(self.plat_egg_loc.to_bytes(2, byteorder="big"))
        output.extend(self.plat_met_loc.to_bytes(2, byteorder="big"))

        return bytes(output)

    def parse_c_block(self, data: bytes) -> None:
        nickname_bytes = data[:0x16]
        self.nickname = decode_text(nickname_bytes, 11)
        self.unusedC1 = data[0x16]
        self.game_of_origin = data[0x17]
        self.sinnoh_ribbons_2 = int.from_bytes(data[0x18:0x1C], byteorder="big")
        self.unusedC2 = int.from_bytes(data[0x1C:0x20], byteorder="big")

    def build_c_block(self) -> bytes:
        nickname = self.nickname[:10] # trim nickname past 10 characters
        output = bytearray()
        for char in nickname:
            output.extend(PBR_ENCODING[char].to_bytes(2, byteorder="big"))
        output.extend([0xFF, 0xFF])
        output.extend([0] * ((10 - len(nickname)) * 2))
        output.append(self.unusedC1)
        output.append(self.game_of_origin)
        output.extend(self.sinnoh_ribbons_2.to_bytes(4, byteorder="big"))
        output.extend(self.unusedC2.to_bytes(4, byteorder="big"))

        return bytes(output)

    def parse_d_block(self, data: bytes) -> None:
        trainer_bytes = data[:0x10]
        self.trainer_name = decode_text(trainer_bytes, 8)
        self.egg_year = data[0x10]
        self.egg_month = data[0x11]
        self.egg_day = data[0x12]
        self.met_year = data[0x13]
        self.met_month = data[0x14]
        self.met_day = data[0x15]
        self.dp_egg_loc = int.from_bytes(data[0x16:0x18], byteorder="big")
        self.dp_met_loc = int.from_bytes(data[0x18:0x1A], byteorder="big")
        self.pokerus = data[0x1A]
        self.pokeball = data[0x1B]
        self.met_level = data[0x1C]
        self.encounter_type = data[0x1D]
        self.hgss_pokeball = data[0x1E]
        self.mood = data[0x1F]

    def build_d_block(self) -> bytes:
        trainer_name = self.trainer_name[:7]
        output = bytearray()
        for char in trainer_name:
            output.extend(PBR_ENCODING[char].to_bytes(2, byteorder="big"))
        output.extend([0xFF, 0xFF])
        output.extend([0] * ((7 - len(trainer_name)) * 2))
        output.append(self.egg_year)
        output.append(self.egg_month)
        output.append(self.egg_day)
        output.append(self.met_year)
        output.append(self.met_month)
        output.append(self.met_day)
        output.extend(self.dp_egg_loc.to_bytes(2, byteorder="big"))
        output.extend(self.dp_met_loc.to_bytes(2, byteorder="big"))
        output.append(self.pokerus)
        output.append(self.pokeball)
        output.append(self.met_level)
        output.append(self.encounter_type)
        output.append(self.hgss_pokeball)
        output.append(self.mood)

        return bytes(output)

    @classmethod
    def create_from_binary(cls, data: bytes) -> Gen4Pokemon:
        mon = Gen4Pokemon()
        mon.personality_value = int.from_bytes(data[0x0:0x4], byteorder="big")
        mon.flagsBase = int.from_bytes(data[0x4:0x6], byteorder="big")
        mon.checksum = int.from_bytes(data[0x6:0x8], byteorder="big")

        block_functions = {
            "A": mon.parse_a_block,
            "B": mon.parse_b_block,
            "C": mon.parse_c_block,
            "D": mon.parse_d_block,
        }

        blocks = [data[0x8 + (i*0x20):0x28 + (0x20*i)] for i in range(4)]
        block_shuffle = BLOCK_ORDERS[((mon.personality_value & 0x3E000) >> 0xD) % 24]
        for i, block in enumerate(blocks):
            block_functions[block_shuffle[i]](block)

        return mon

    def build_binary(self) -> bytes:
        output = bytearray()
        output.extend(int.to_bytes(self.personality_value, 4, byteorder="big"))
        output.extend(int.to_bytes(self.flagsBase, 2, byteorder="big"))

        blocks = {
            "A": self.build_a_block(),
            "B": self.build_b_block(),
            "C": self.build_c_block(),
            "D": self.build_d_block(),
        }

        checksum = 0
        for block in blocks.values():
            for i in range(0x10):
                checksum += int.from_bytes(block[(2*i):(2*i)+2], byteorder="big")

        checksum &= 0xFFFF
        self.checksum = checksum

        output.extend(int.to_bytes(self.checksum, 2, byteorder="big"))

        block_shuffle = BLOCK_ORDERS[((self.personality_value & 0x3E000) >> 0xD) % 24]
        for block in block_shuffle:
            output.extend(blocks[block])

        return bytes(output)

    @classmethod
    def create_from_wonder_trade_json(cls, json_str: str) -> Gen4Pokemon:
        import time
        from .pokemon_data import id_to_mon, mon_to_id, language_to_id, move_to_id, move_data
        from worlds.pokemon_revo.pokemon_generator import pid_to_ability_for_species, pid_to_gender_for_species

        json_data: dict[str, any] = json.loads(json_str)
        mon = Gen4Pokemon()

        json_values = [
            "language", "nickname", "personality", "species", "item", "experience", "ivs", "evs",
            "conditions", "pokerus", "game", "location_met", "level_met", "ball", "moves", "trainer"
        ]
        json_to_mon_values = {
            "language": "language", "nickname": "nickname", "personality": "personality_value",
            "species": "species", "item": "held_item", "experience": "experience",
            "ivs": None, "evs": ["hp_ev", "atk_ev", "def_ev", "spe_ev", "spa_ev", "spd_ev"],
            "conditions": ["cool", "beauty", "cute", "smart", "tough", "sheen"],
            "pokerus": "pokerus", "game": "game_of_origin", "location_met": "dp_met_loc",
            "level_met": "met_level", "ball": "pokeball",
            "moves": None, "trainer": None
        }
        # Account for incompatible values.
        data_in_json = list(json_data.keys())

        if "moves" in data_in_json:
            for i in range(4):
                if json_data["moves"][i][0] > 467:
                    json_data["moves"].pop(i)

            if len(json_data["moves"]) == 0:
                # No moves available, add Tackle as a failsafe.
                json_data["moves"].append([move_to_id["Tackle"], move_data[move_to_id["Tackle"]]["pp"], 0])
            if len(json_data["moves"]) < 4:
                for _ in range(4 - len(json_data["moves"])):
                    json_data["moves"].append([0,0,0])
        else:
            json_data["moves"] = [[move_to_id["Tackle"], move_data[move_to_id["Tackle"]]["pp"], 0]]
            for _ in range(3):
                json_data["moves"].append([0,0,0])

        if "item" in data_in_json and (json_data["item"] > 464 or 112 <= json_data["item"] <= 134):
            json_data["item"] = 0

        for value in json_values:
            # Account for optional or accidentaly missed fields.
            if value in data_in_json:
                if value == "ivs":
                    ivs: int = 0
                    for i in range(6):
                        ivs += json_data["ivs"][i] << (27 - i * 5)
                    if (
                        (
                            mon.nickname != id_to_mon[mon.species].removesuffix("-Plant").removesuffix("-Normal").upper()
                            and mon.species not in [mon_to_id["Nidoran F"], mon_to_id["Nidoran M"]]
                        )
                        or (mon.species == mon_to_id["Nidoran F"] and mon.nickname != "NIDORAN㌩")
                        or (mon.species == mon_to_id["Nidoran M"] and mon.nickname != "NIDORAN㌨")
                    ):
                        ivs = ivs | 0x1 # Set Nickname flag
                    mon.ivs = ivs
                elif value == "moves":
                    mon.move1 = json_data["moves"][0][0]
                    mon.move1_pp = json_data["moves"][0][1]
                    mon.ppup_1 = json_data["moves"][0][2]
                    mon.move2 = json_data["moves"][1][0]
                    mon.move2_pp = json_data["moves"][1][1]
                    mon.ppup_2 = json_data["moves"][1][2]
                    mon.move3 = json_data["moves"][2][0]
                    mon.move3_pp = json_data["moves"][2][1]
                    mon.ppup_3 = json_data["moves"][2][2]
                    mon.move4 = json_data["moves"][3][0]
                    mon.move4_pp = json_data["moves"][3][1]
                    mon.ppup_4 = json_data["moves"][3][2]
                elif value == "trainer":
                    mon.trainer_name = json_data["trainer"]["name"]
                    mon.sid = ((json_data["trainer"]["id"] >> 16) & 0xFFFF)
                    mon.tid = json_data["trainer"]["id"] & 0xFFFF
                    mon.met_level += json_data["trainer"]["female"]
                elif value == "level_met":
                    mon.__setattr__(json_to_mon_values[value], json_data[value] << 1)
                elif value == "language":
                    mon.language = language_to_id[json_data[value]]
                elif value == "location_met":
                    if 1 <= mon.game_of_origin <= 5 or 7 <= mon.game_of_origin <= 8:
                        # Game is RSE, FRLG or HGSS
                        mon.dp_met_loc = 55 # Pal Park
                    elif 10 <= mon.game_of_origin <= 12:
                        # Game is DPPt
                        mon.dp_met_loc = json_data[value]
                    else:
                        mon.dp_met_loc = 2001 # Link Trade
                elif value == "ball":
                    if json_data[value] < 1 or json_data[value] > 16:
                        mon.hgss_pokeball = json_data[value]
                        mon.pokeball = 4 # Poké Ball
                    else:
                        mon.pokeball = json_data[value]
                elif type(json_to_mon_values[value]) is list:
                    for i in range(len(json_to_mon_values[value])):
                        mon.__setattr__(json_to_mon_values[value][i], json_data[value][i])
                else:
                    mon.__setattr__(json_to_mon_values[value], json_data[value])
        mon.ability = pid_to_ability_for_species(mon.personality_value, mon.species)
        mon.flagsB = pid_to_gender_for_species(mon.personality_value, mon.species) << 13
        if mon.species == mon_to_id["Unown"] and (1 <= mon.game_of_origin <= 5 or mon.game_of_origin == 15):
            mon.flagsB += pid_to_gen3_unown_form(mon.personality_value) << 8
        date = time.localtime(time.time())
        year_length = len(str(date.tm_year))
        mon.met_year = int(str(date.tm_year)[year_length - 2:year_length])
        mon.met_month = date.tm_mon
        mon.met_day = date.tm_mday

        return mon

    def build_wonder_trade_json(self) -> str:
        from .pokemon_data import id_to_language, pokemon_data

        json_object = {
            "version": "1",
            "personality": self.personality_value,
            "nickname": self.nickname,
            "language": id_to_language[self.language],
            "species": self.species,
            "item": self.held_item,
            "experience": self.experience,
            "ability": self.personality_value & 0b1 if pokemon_data[self.species]["ability2"] != 0 else 0,
            "ivs": [(self.ivs >> (2 + i * 5)) & 0x1F for i in range(5, -1, -1)],
            "evs": [self.hp_ev, self.atk_ev, self.def_ev, self.spe_ev, self.spa_ev, self.spd_ev],
            "conditions": [self.cool, self.beauty, self.cute, self.smart, self.tough, self.sheen],
            "pokerus": self.pokerus,
            "location_met": self.dp_met_loc,
            "level_met": self.met_level >> 1,
            "game": self.game_of_origin,
            "ball": self.pokeball if self.hgss_pokeball == 0 else self.hgss_pokeball,
            "moves": [
                [self.move1, self.move1_pp, self.ppup_1],
                [self.move2, self.move2_pp, self.ppup_2],
                [self.move3, self.move3_pp, self.ppup_3],
                [self.move4, self.move4_pp, self.ppup_4],
            ],
            "trainer": {
                "name": self.trainer_name,
                "id": (self.sid << 16) | self.tid,
                "female": self.met_level & 0b1,
            },
        }

        return json.dumps(json_object)

    def __repr__(self):
        return f"{self.nickname}: Species {self.species}"

def decode_text(text: bytes, text_length: int) -> str:
    decoded_text = ""
    for i in range(text_length):
        char = int.from_bytes(text[(i*2):(i*2)+2], byteorder="big")
        if char == 0xFFFF or char == 0x00:
            break
        decoded_text += PBR_ENCODING_INVERSE[char]
    return decoded_text

def pid_to_gen3_unown_form(pid: int) -> int:
    form = pid & 0b11
    form += ((pid >> 8) & 0b11) << 2
    form += ((pid >> 16) & 0b11) << 4
    form += ((pid >> 24) & 0b11) << 6

    return form % 28

# Note 1: PBR also double checks the validity of Pokemon copied from games;
# however, instead of actually setting the bad_egg flag, it sets bit 0xD.