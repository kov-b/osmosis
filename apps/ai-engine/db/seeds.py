"""Idempotent reference data seeds: 11 life domains and 8 circadian slots."""

import asyncio
import os
import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import LifestyleSlot, TaxonomyNode
from db.session import build_async_engine, build_session_factory, rls_user_session

DEMO_SYSTEM_USER_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")


@dataclass(frozen=True)
class DomainSeed:
    slug: str
    name: str
    validation_lens: str
    description: str
    sort_order: int


@dataclass(frozen=True)
class CircadianSlotSeed:
    slot_key: str
    label: str
    zeitgeber_cue: str
    default_window: str
    max_active_capacity: int
    sort_order: int


SEEDED_DOMAINS: tuple[DomainSeed, ...] = (
    DomainSeed(
        slug="sleep-circadian",
        name="Sleep & Circadian Biology",
        validation_lens="empirical",
        description="Light exposure, thermal regulation, sleep architecture, and wind-down.",
        sort_order=1,
    ),
    DomainSeed(
        slug="nutrition-metabolic",
        name="Nutrition & Metabolic Health",
        validation_lens="empirical",
        description="Glycemic control, protein timing, hydration, micronutrients, and gut health.",
        sort_order=2,
    ),
    DomainSeed(
        slug="movement-fitness",
        name="Movement & Physical Conditioning",
        validation_lens="empirical",
        description="Zone 2 cardio, hypertrophy, mobility, posture, and VO2 max protocols.",
        sort_order=3,
    ),
    DomainSeed(
        slug="neuroscience-focus",
        name="Neuroscience & Cognitive Focus",
        validation_lens="empirical",
        description="Attention regulation, ultradian cycles, autonomic arousal, and stress reset.",
        sort_order=4,
    ),
    DomainSeed(
        slug="preventive-health-longevity",
        name="Preventive Health & Biomarkers",
        validation_lens="empirical",
        description="Cardiometabolic markers, recovery, oral/ocular hygiene, and longevity.",
        sort_order=5,
    ),
    DomainSeed(
        slug="dermatology-skincare",
        name="Dermatology & Barrier Health",
        validation_lens="empirical",
        description="Photoprotection (SPF), retinoids, barrier hydration, and topical safety.",
        sort_order=6,
    ),
    DomainSeed(
        slug="ai-systems-engineering",
        name="AI & Systems Engineering",
        validation_lens="technical",
        description="Architecture patterns, evals, retrieval trade-offs, and debugging rigor.",
        sort_order=7,
    ),
    DomainSeed(
        slug="deep-work-productivity",
        name="Deep Work & Execution Systems",
        validation_lens="technical",
        description="Context-switch reduction, time-blocking, Maker schedules, and tooling.",
        sort_order=8,
    ),
    DomainSeed(
        slug="learning-memory",
        name="Learning Science & Memory",
        validation_lens="empirical",
        description="Active recall, spaced repetition, interleaving, and synthesis.",
        sort_order=9,
    ),
    DomainSeed(
        slug="mindfulness-contemplative",
        name="Mindfulness & Contemplative Practice",
        validation_lens="traditional",
        description="Breathwork, meditation, non-dual awareness, and somatic grounding.",
        sort_order=10,
    ),
    DomainSeed(
        slug="behavioral-psychology-mental-models",
        name="Behavioral Design & Mental Models",
        validation_lens="traditional",
        description="Tiny Habits anchoring, decision heuristics, and cognitive bias checks.",
        sort_order=11,
    ),
)

SEEDED_CIRCADIAN_SLOTS: tuple[CircadianSlotSeed, ...] = (
    CircadianSlotSeed(
        slot_key="upon_waking",
        label="Upon Waking",
        zeitgeber_cue="After my feet touch the floor in the morning",
        default_window="06:30-07:30",
        max_active_capacity=3,
        sort_order=1,
    ),
    CircadianSlotSeed(
        slot_key="morning_ramp",
        label="Morning Ramp",
        zeitgeber_cue="After morning outdoor light and hydration",
        default_window="07:30-09:00",
        max_active_capacity=3,
        sort_order=2,
    ),
    CircadianSlotSeed(
        slot_key="deep_work",
        label="Deep Work",
        zeitgeber_cue="When I sit down to open my primary work session",
        default_window="09:00-12:30",
        max_active_capacity=3,
        sort_order=3,
    ),
    CircadianSlotSeed(
        slot_key="midday_fuel",
        label="Midday Fuel",
        zeitgeber_cue="Right after finishing my midday meal",
        default_window="12:30-14:00",
        max_active_capacity=3,
        sort_order=4,
    ),
    CircadianSlotSeed(
        slot_key="afternoon_reset",
        label="Afternoon Reset",
        zeitgeber_cue="When the post-lunch afternoon energy dip begins",
        default_window="14:00-17:00",
        max_active_capacity=3,
        sort_order=5,
    ),
    CircadianSlotSeed(
        slot_key="evening_movement",
        label="Evening Movement",
        zeitgeber_cue="After closing my work laptop for the day",
        default_window="17:00-19:30",
        max_active_capacity=3,
        sort_order=6,
    ),
    CircadianSlotSeed(
        slot_key="wind_down",
        label="Wind-Down",
        zeitgeber_cue="When dimming household lights two hours before bed",
        default_window="19:30-22:00",
        max_active_capacity=3,
        sort_order=7,
    ),
    CircadianSlotSeed(
        slot_key="sleep",
        label="Sleep",
        zeitgeber_cue="When getting into bed and placing phone away",
        default_window="22:00-06:30",
        max_active_capacity=3,
        sort_order=8,
    ),
)


async def seed_taxonomy_domains(session: AsyncSession) -> int:
    """Idempotently upsert the 11 canonical life domains into `taxonomy_nodes`."""
    for domain in SEEDED_DOMAINS:
        deterministic_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"osmosis.domain.{domain.slug}")
        stmt = (
            pg_insert(TaxonomyNode)
            .values(
                id=deterministic_id,
                slug=domain.slug,
                name=domain.name,
                axis_level="domain",
                parent_id=None,
                validation_lens=domain.validation_lens,
                description=domain.description,
                sort_order=domain.sort_order,
            )
            .on_conflict_do_update(
                index_elements=[TaxonomyNode.slug],
                set_={
                    "name": domain.name,
                    "validation_lens": domain.validation_lens,
                    "description": domain.description,
                    "sort_order": domain.sort_order,
                },
            )
        )
        await session.execute(stmt)
    result = await session.execute(
        text("SELECT count(*) FROM taxonomy_nodes WHERE axis_level = 'domain'")
    )
    return int(result.scalar_one())


async def seed_user_lifestyle_slots(session: AsyncSession, user_id: uuid.UUID) -> int:
    """Idempotently upsert the 8 chronobiological circadian slots for `user_id`."""
    for slot in SEEDED_CIRCADIAN_SLOTS:
        deterministic_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"osmosis.slot.{user_id}.{slot.slot_key}")
        stmt = (
            pg_insert(LifestyleSlot)
            .values(
                id=deterministic_id,
                user_id=user_id,
                slot_key=slot.slot_key,
                label=slot.label,
                zeitgeber_cue=slot.zeitgeber_cue,
                default_window=slot.default_window,
                max_active_capacity=slot.max_active_capacity,
                sort_order=slot.sort_order,
            )
            .on_conflict_do_update(
                constraint="uq_lifestyle_slots_user_slot_key",
                set_={
                    "label": slot.label,
                    "zeitgeber_cue": slot.zeitgeber_cue,
                    "default_window": slot.default_window,
                    "sort_order": slot.sort_order,
                },
            )
        )
        await session.execute(stmt)
    result = await session.execute(
        text("SELECT count(*) FROM lifestyle_slots WHERE user_id = :uid"),
        {"uid": str(user_id)},
    )
    return int(result.scalar_one())


async def seed_all(database_url: str, user_id: uuid.UUID = DEMO_SYSTEM_USER_ID) -> tuple[int, int]:
    """Run full idempotent domain + circadian-slot seed against `database_url`."""
    engine = build_async_engine(database_url)
    session_factory = build_session_factory(engine)
    try:
        async with session_factory() as session, session.begin():
            domain_count = await seed_taxonomy_domains(session)
        async with rls_user_session(session_factory, user_id=user_id) as rls_sess:
            slot_count = await seed_user_lifestyle_slots(rls_sess, user_id=user_id)
        return domain_count, slot_count
    finally:
        await engine.dispose()


def main() -> None:
    db_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/osmosis",
    )
    domains, slots = asyncio.run(seed_all(db_url))
    print(f"Seeded {domains} taxonomy domains and {slots} circadian slots idempotently.")


if __name__ == "__main__":
    main()
