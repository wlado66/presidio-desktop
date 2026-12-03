"""Operacje na profilach."""

import regex
import yaml
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.regex_safety import PRESIDIO_FLAGS, UnsafeRegexError, ensure_safe_regex
from app.db.models import Profile
from app.profiles.schemas import BUILTIN_PROFILES, ProfileData, ProfileOut


class ProfileError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def to_out(row: Profile) -> ProfileOut:
    return ProfileOut(
        id=row.id, builtin=row.builtin, **ProfileData.model_validate(row.data).model_dump()
    )


def seed_builtin(session: Session) -> None:
    """Dodaje profile wbudowane, których jeszcze nie ma."""
    existing = set(session.scalars(select(Profile.name)))
    for profile in BUILTIN_PROFILES:
        if profile.name not in existing:
            session.add(Profile(name=profile.name, builtin=True, data=profile.model_dump()))
    session.commit()


def list_profiles(session: Session) -> list[ProfileOut]:
    rows = session.scalars(select(Profile).order_by(Profile.builtin.desc(), Profile.id))
    return [to_out(r) for r in rows]


def get_profile(session: Session, profile_id: int) -> Profile:
    row = session.get(Profile, profile_id)
    if row is None:
        raise ProfileError("Nie znaleziono profilu.", 404)
    return row


def check_regexes(data: ProfileData) -> None:
    """Lista dozwolona w trybie „regex”: każdy wpis musi być poprawnym i szybkim wzorcem
    (Presidio łączy je w jedno wyrażenie i stosuje do każdego wykrycia; ReDoS)."""
    if data.allow_list_match != "regex":
        return
    for entry in data.allow_list:
        try:
            regex.compile(entry, PRESIDIO_FLAGS)
            ensure_safe_regex(entry)
        except regex.error as exc:
            raise ProfileError(
                f"Lista dozwolona: „{entry[:60]}” nie jest poprawnym wyrażeniem regularnym.", 422
            ) from exc
        except UnsafeRegexError as exc:
            raise ProfileError(f"Lista dozwolona: „{entry[:60]}”. {exc}", 422) from exc


def create_profile(session: Session, data: ProfileData) -> ProfileOut:
    check_regexes(data)
    row = Profile(name=data.name, builtin=False, data=data.model_dump())
    session.add(row)
    _commit(session)
    return to_out(row)


def update_profile(session: Session, profile_id: int, data: ProfileData) -> ProfileOut:
    row = get_profile(session, profile_id)
    if row.builtin:
        raise ProfileError("Profilu wbudowanego nie można zmieniać. Utwórz kopię.", 409)
    check_regexes(data)
    row.name = data.name
    row.data = data.model_dump()
    _commit(session)
    return to_out(row)


def add_phrase(
    session: Session, profile_id: int, kind: str, phrase: str
) -> tuple[ProfileOut, bool]:
    """Dopisuje frazę do listy ignorowanych (allow_list) albo zawsze anonimizowanych
    (deny_list). Zwraca profil i informację, czy fraza była nowa."""
    row = get_profile(session, profile_id)
    data = ProfileData.model_validate(row.data)
    phrase = phrase.strip()
    if not phrase:
        raise ProfileError("Fraza nie może być pusta.", 422)
    target = data.allow_list if kind == "allow" else data.deny_list
    other = data.deny_list if kind == "allow" else data.allow_list
    if phrase in other:
        raise ProfileError("Ta fraza jest już na drugiej liście profilu. Najpierw ją usuń.", 409)
    added = phrase not in target
    if added:
        target.append(phrase)
    return update_profile(session, profile_id, data), added


def delete_profile(session: Session, profile_id: int) -> None:
    row = get_profile(session, profile_id)
    if row.builtin:
        raise ProfileError("Profilu wbudowanego nie można usunąć.", 409)
    session.delete(row)
    session.commit()


def export_yaml(row: Profile) -> str:
    data = ProfileData.model_validate(row.data).model_dump(mode="json")
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def import_yaml(session: Session, text: str) -> ProfileOut:
    try:
        # Profil nie potrzebuje kotwic i aliasów YAML; odrzucamy je, bo zagnieżdżone aliasy
        # („billion laughs”) rozrastają się wykładniczo przy walidacji.
        if any(isinstance(event, yaml.AliasEvent) for event in yaml.parse(text)):
            raise ProfileError("Plik YAML zawiera aliasy (*), które nie są obsługiwane.", 422)
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ProfileError(f"Niepoprawny plik YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ProfileError("Plik YAML nie zawiera profilu.")
    data = ProfileData.model_validate(raw)
    existing = set(session.scalars(select(Profile.name)))
    base, n = data.name, 2
    while data.name in existing:
        data.name = f"{base} ({n})"
        n += 1
    return create_profile(session, data)


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ProfileError("Profil o tej nazwie już istnieje.", 409) from exc
