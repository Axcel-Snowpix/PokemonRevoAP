from dataclasses import dataclass

from Options import (
    Choice, OptionGroup, PerGameCommonOptions, Range, Toggle, DefaultOnToggle,
    NamedRange, OptionSet, FreeText, DeathLink as DeathLinkBase, StartInventoryPool
)

class DeathLink(DeathLinkBase):
    """
    When you die, everyone who enabled death link dies. Of course, the reverse is true too.

    This can be changed mid-game by using the /death_link command in the client.
    """
    display_name = "Death Link"

class DeathLinkMode(Choice):
    """
    Determines how death links will be sent and received.

    Battle Loss: Death links will be sent when you lose a battle, 
    and will cause you to instantly lose the current battle when received.
    Pokémon Faint: Death links will be sent when one of your Pokémon faint,
    and will cause one of the Pokémon you have out in battle to faint when received.

    This can be changed mid-game by using the /death_link_mode command in the client.
    """
    display_name = "Death Link Mode"
    option_battle_loss = 0
    option_pokemon_faint = 1
    default = 0

class DeathLinkGroup(FreeText):
    """
    Death Link only applies to players with an identical Group name.
    Games that don't support the Group option count as having an empty group name.

    This can be changed mid-game by using the /death_link_group command in the client.
    """
    display_name = "Death Link Group"

class DamageLink(Toggle):
    """
    Damage is shared across slots.

    This can be changed mid-game by using the /damage_link command in the client.
    """
    display_name = "Damage Link"

class DamageLinkGroup(FreeText):
    """
    Damage Link only applies to players with an identical Group name.
    Games that don't support the Group option count as having an empty group name.

    This can be changed mid-game by using the /damage_link_group command in the client.
    """
    display_name = "Damage Link Group"
    rich_text_doc = True

class GoalUnlockMethod(Choice):
    """
    Determines how Stargazer Colosseum (your goal) will be unlocked.

    Badge Hunt: Stargazer Colosseum will be unlocked once you get a certain number of Pokétopia Badges (macguffin item).
    Colosseum Clears: Stargazer Colosseum will be unlocked once you beat a certain number of Colosseums.
    Both: Both of the above requirements will need to be met before Stargazer Colosseum can be unlocked.
    """
    display_name = "Goal Unlock Method"
    option_badge_hunt = 0
    option_colosseum_clears = 1
    option_both = 2
    default = 0

class RequiredBadgeAmount(Range):
    """
    The number of Pokétopia Badges required to unlock Stargazer Colosseum.
    This option may be decreased if there aren't enough locations.
    This option only matters if Goal Unlock Method is set to either Badge Hunt or Both.
    """
    display_name = "Required Badge Amount"
    range_start = 3
    range_end = 50
    default = 5

class TotalBadgeAmount(Range):
    """
    The total number of Pokétopia Badges in the item pool.
    This option may be decreased if there aren't enough locations.
    If this option is set to a lower number than Required Badge Amount, then it will be increased to match.
    This option only matters if Goal Unlock Method is set to either Badge Hunt or Both.
    """
    display_name = "Total Badge Amount"
    range_start = 3
    range_end = 50
    default = 8

class ColosseumClearCount(Range):
    """
    The number of Colosseums needed to be cleared to unlock Stargazer Colosseum.
    This option only matters if Goal Unlock Method is set to either Colosseum Clears or Both.
    """
    display_name = "Colosseum Clear Count"
    range_start = 4
    range_end = 9
    default = 5

class RemoveGoalLocations(DefaultOnToggle):
    """
    Whether locations in Stargazer Colosseum should be removed.
    """
    display_name = "Remove Goal Locations"

class StartingColosseumAmount(NamedRange):
    """
    The number of random Colosseums you will start with.
    Set this to "Vanilla" to begin with the vanilla starter Colosseums (Gateway and Main Street Colosseums).
    """
    display_name = "Starting Colosseum Amount"
    range_start = 1
    range_end = 3
    special_range_names = {"vanilla": -1}
    default = 2

class StartingColosseumPool(OptionSet):
    """
    The Colosseums that can be chosen for you to start with.
    If the number of Colosseums set in this option is lower than the Starting Colosseum Amount,
    then random ones will be added to the pool until the number matches.
    """
    display_name = "Starting Colosseum Pool"
    valid_keys = [
        "Gateway Colosseum",
        "Main Street Colosseum",
        "Waterfall Colosseum",
        "Neon Colosseum",
        "Crystal Colosseum",
        "Sunny Park Colosseum",
        "Magma Colosseum",
        "Courtyard Colosseum",
        "Sunset Colosseum",
    ]
    default = valid_keys.copy()

class RandomizeRentalPasses(DefaultOnToggle):
    """
    Whether Rental Passes should be added to the item pool.
    Getting new Rental Passes from Gateway Colosseum will give you checks.
    """
    display_name = "Randomize Rental Passes"

class StartingRentalPass(Choice):
    """
    The Rental Pass that you will start with.
    This option only matters if Randomize Rental Passes is turned on.
    """
    display_name = "Starting Rental Pass"
    option_cyndy = 0
    option_nate = 1
    option_tommy = 2
    option_daisy = 3
    option_joel = 4
    option_natalie = 5
    default = "random"

class Battlesanity(DefaultOnToggle):
    """
    Adds checks for winning each individual battle in a given Colosseum.
    """
    display_name = "Battlesanity"

class RandomizeRentalPassPokemon(Toggle):
    """
    Randomizes the Pokémon in each Rental Pass.

    The Pokémon's sets will be based on other options.
    """
    display_name = "Randomize Rental Pass Pokémon"

class AllowDuplicatesInRentalPasses(Toggle):
    """
    Determines whether Rental Passes can have multiple Pokémon of the same species.

    This option only matters if Randomize Rental Pass Pokémon is enabled.
    """
    display_name = "Allow Duplicates in Rental Passes"

class RentalPassMaxBSTDifference(NamedRange):
    """
    Determines the maximum difference in Base Stat Total a Pokémon in a Rental Pass
    can have compared to its vanilla counterpart.
    Set this to "Disabled" to allow any Pokémon regardless of BST.

    This option only matters if Randomize Rental Pass Pokémon is enabled.
    """
    display_name = "Rental Pass Max BST Difference"
    range_start = 1
    range_end = 100
    special_range_names = {"disabled": -1}
    default = "disabled"

class ExcludeRentalPassPokemonFromItemPool(Toggle):
    """
    Ensures that Pokémon that are in a Rental Pass' team will not be added to the item pool.
    """
    display_name = "Exclude Rental Pass Pokémon From Item Pool"

class PokemonSetType(Choice):
    """
    Determines what type of set randomized Pokémon will have.

    Presets: Pokémon will have presets made for Archipelago.
    Randomized: Pokémon will have randomly generated sets.
    """
    display_name = "Pokémon Sets"
    option_presets = 0
    option_randomized = 1
    default = 0

class WeakerPokemon(Toggle):
    """
    Sets randomized Pokémon to level 30 instead of 50, and limits available species to weaker ones.
    This allows you to better match the opponent's strength and increase the game's difficulty.
    """
    display_name = "Weaker Pokémon"

class PokemonWeight(Range):
    """
    Determines the weighted chance of Pokémon being added when filling the item pool.
    Pokémon will be automatically added to the storage when received.
    No duplicate species will be added to the item pool, unless all other filler items are set to 0 weight.
    """
    display_name = "Pokémon Weight"
    range_start = 0
    range_end = 50
    default = 25

class PokeCouponWeight(Range):
    """
    Determines the weighted chance of Poké Coupons being added when filling the item pool.
    """
    display_name = "Poké Coupon Weight"
    range_start = 0
    range_end = 50
    default = 10

class HealingItemWeight(Range):
    """
    Determines the weighted chance of healing items being added when filling the item pool.
    These will instantly heal one of your currently sent out Pokémon when possible.
    """
    display_name = "Healing Item Weight"
    range_start = 0
    range_end = 50
    default = 8

class StatBoostWeight(Range):
    """
    Determines the weighted chance of stat boosting items being added when filling the item pool.
    These will instantly increase a stat of one of your currently sent out Pokémon when possible.
    """
    display_name = "Stat Boost Weight"
    range_start = 0
    range_end = 50
    default = 10

class PerfectPointWeight(Range):
    """
    Determines the weighted chance of Perfect Points being added when filling the item pool.
    """
    display_name = "Perfect Point Weight"
    range_start = 0
    range_end = 50
    default = 5

class TrapPercentageChance(Range):
    """
    Determines the percentage chance of a trap being added when filling the item pool.
    """
    display_name = "Trap Percentage Chance"
    range_start = 0
    range_end = 100
    default = 10

class StatusConditionTrapWeight(Range):
    """
    Determines the weighted chance of Status Conditions being chosen when adding traps to the item pool.
    These will instantly give one of your currently sent out Pokémon a Non-Volatile Status Condition.
    """
    display_name = "Status Condition Trap Weight"
    range_start = 0
    range_end = 50
    default = 10

class StatDropTrapWeight(Range):
    """
    Determines the weighted chance of stat drops being chosen when adding traps to the item pool.
    These will instantly decrease a stat of one of your currently sent out Pokémon when possible.
    """
    display_name = "Stat Drop Trap Weight"
    range_start = 0
    range_end = 50
    default = 10

class AllowAccuracyDropTrap(Toggle):
    """
    Allows Accuracy Drop Traps to be chosen when adding a stat drop trap to the item pool.
    """
    display_name = "Allow Accuracy Drop Trap"

class MetronomeTrapWeight(Range):
    """
    Determines the weighted chance of Metronome Traps being chosen when adding traps to the item pool.
    These will force one of your currently sent out Pokémon to use Metronome for a single turn.
    """
    display_name = "Metronome Trap Weight"
    range_start = 0
    range_end = 50
    default = 5

class DSGameVersion(Choice):
    """
    Determines the DS Game version.
    This affects Mysterial's Masters Battle teams.
    """
    display_name = "DS Game Version"
    option_none = 0
    option_diamond = 1
    option_pearl = 2
    default = 0

@dataclass
class PBROptions(PerGameCommonOptions):
    death_link: DeathLink
    death_link_mode: DeathLinkMode
    death_link_group: DeathLinkGroup
    damage_link: DamageLink
    damage_link_group: DamageLinkGroup
    goal_unlock_method: GoalUnlockMethod
    required_badge_amount: RequiredBadgeAmount
    total_badge_amount: TotalBadgeAmount
    colosseum_clear_count: ColosseumClearCount
    remove_goal_locations: RemoveGoalLocations
    starting_colosseum_amount: StartingColosseumAmount
    starting_colosseum_pool: StartingColosseumPool
    randomize_rental_passes: RandomizeRentalPasses
    starting_rental_pass: StartingRentalPass
    battlesanity: Battlesanity
    randomize_rental_pass_pokemon: RandomizeRentalPassPokemon
    allow_duplicates_in_rental_passes: AllowDuplicatesInRentalPasses
    rental_pass_max_bst_difference: RentalPassMaxBSTDifference
    exclude_rental_pass_pokemon_from_item_pool: ExcludeRentalPassPokemonFromItemPool
    pokemon_set_type: PokemonSetType
    weaker_pokemon: WeakerPokemon
    pokemon_weight: PokemonWeight
    poke_coupon_weight: PokeCouponWeight
    healing_item_weight: HealingItemWeight
    stat_boost_weight: StatBoostWeight
    perfect_point_weight: PerfectPointWeight
    trap_percentage_chance: TrapPercentageChance
    status_condition_trap_weight: StatusConditionTrapWeight
    stat_drop_trap_weight: StatDropTrapWeight
    allow_accuracy_drop_trap: AllowAccuracyDropTrap
    metronome_trap_weight: MetronomeTrapWeight
    ds_game_version: DSGameVersion
    start_inventory_from_pool: StartInventoryPool

option_groups = [
    OptionGroup(
        "Goal Options",
        [GoalUnlockMethod, RequiredBadgeAmount, TotalBadgeAmount, ColosseumClearCount, RemoveGoalLocations],
    ),
    OptionGroup(
        "Main Options",
        [StartingColosseumAmount, StartingColosseumPool, Battlesanity],
    ),
    OptionGroup(
        "Rental Pass Options",
        [
            RandomizeRentalPasses, StartingRentalPass, RandomizeRentalPassPokemon,
            AllowDuplicatesInRentalPasses, RentalPassMaxBSTDifference, ExcludeRentalPassPokemonFromItemPool
        ]
    ),
    OptionGroup(
        "Pokémon Set Options",
        [
            PokemonSetType, WeakerPokemon
        ],
    ),
    OptionGroup(
        "Filler Item Options",
        [PokemonWeight, PokeCouponWeight, HealingItemWeight, StatBoostWeight, PerfectPointWeight],
    ),
    OptionGroup(
        "Trap Options",
        [
            TrapPercentageChance, StatusConditionTrapWeight, StatDropTrapWeight, AllowAccuracyDropTrap,
            MetronomeTrapWeight
        ],
    ),
    OptionGroup(
        "Miscellaneous Options",
        [DSGameVersion],
    )
]