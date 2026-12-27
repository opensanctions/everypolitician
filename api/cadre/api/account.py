"""Account routes: admin manages the jobs and users that call the API."""

from fastapi import APIRouter, Depends, status

from cadre.api.params import NOTE, LimitQuery, OffsetQuery, OperationDep
from cadre.auth import AccountDep, require_account, requires
from cadre.authz import Action, Resource
from cadre.db import ConnDep
from cadre.exc import Forbidden, NotFound
from cadre.logic import account as logic
from cadre.logic.operation import commit
from cadre.model import Account, AccountKind
from cadre.shapes.account import (
    AccountCreate,
    AccountCreated,
    AccountName,
    AccountSecret,
    AccountWrite,
)
from cadre.shapes.common import Page

ACCOUNT_READ = requires(Resource.account, Action.read)
ACCOUNT_WRITE = requires(Resource.account, Action.write)

router = APIRouter(prefix="/accounts", tags=["Accounts"])
me_router = APIRouter(tags=["Accounts"])


@me_router.get(
    "/me",
    summary="Get the calling account",
    description=(
        "The account the call's credential names, with its roles, so a client can "
        "shape itself to what the caller may do. Any account may read its own."
    ),
)
async def get_me(account: AccountDep) -> Account:
    return account


@me_router.post(
    "/me/_rotate",
    summary="Replace the calling account's secret",
    description=(
        "A new secret for the caller, shown only this once; the old one stops working. "
        "A user's secret acts as them, with their roles, for scripts and for running "
        "the site locally without IAP."
    ),
    dependencies=[NOTE],
)
async def rotate_my_secret(
    conn: ConnDep, op: OperationDep, account: AccountDep
) -> AccountSecret:
    secret = await logic.rotate_secret(conn, account.id)
    op.touch(Resource.account, account.id)
    await commit(conn, op)
    return AccountSecret(secret=secret)


@router.get("", summary="List accounts", dependencies=[ACCOUNT_READ])
async def list_accounts(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[Account]:
    results, total = await logic.list_accounts(conn, limit, offset)
    return Page(results=results, total=total, limit=limit, offset=offset)


@router.get(
    "/_names",
    summary="List account names",
    dependencies=[Depends(require_account)],
)
async def list_account_names(conn: ConnDep) -> list[AccountName]:
    """List every account's id and name, disabled ones too, to any account, so that
    authors of facts and changes show by name; the rest of an account is admin's. Not
    paged: there are few accounts."""
    names = await logic.list_account_names(conn)
    return [AccountName(id=id, name=name) for id, name in names]


@router.post(
    "",
    summary="Create a job account",
    status_code=status.HTTP_201_CREATED,
    dependencies=[ACCOUNT_WRITE],
)
async def create_account(
    conn: ConnDep, op: OperationDep, data: AccountCreate
) -> AccountCreated:
    account, secret = await logic.create_account(
        conn, AccountKind.job, data.name, None, data.roles
    )
    op.touch(Resource.account, account.id)
    await commit(conn, op)
    return AccountCreated(**account.model_dump(), secret=secret)


@router.get("/{account_id}", summary="Get an account", dependencies=[ACCOUNT_READ])
async def get_account(conn: ConnDep, account_id: int) -> Account:
    account = await logic.get_account(conn, account_id)
    if account is None:
        raise NotFound(f"No account with id {account_id}")
    return account


@router.patch(
    "/{account_id}",
    summary="Change an account's roles, or disable it",
    dependencies=[ACCOUNT_WRITE],
)
async def update_account(
    conn: ConnDep, op: OperationDep, account_id: int, data: AccountWrite
) -> Account:
    account, changed = await logic.update_account(
        conn, account_id, roles=data.roles, disabled=data.disabled
    )
    if changed:
        op.touch(Resource.account, account.id)
    await commit(conn, op)
    return account


@router.post(
    "/{account_id}/_rotate",
    summary="Replace a job account's secret",
    description=(
        "A new secret for a job, shown only this once; the old one stops working. "
        "Refused for a user, whose secret acts as them: only they replace it, at "
        "`/me/_rotate`."
    ),
    dependencies=[ACCOUNT_WRITE, NOTE],
)
async def rotate_secret(
    conn: ConnDep, op: OperationDep, account_id: int
) -> AccountSecret:
    account = await logic.get_account(conn, account_id)
    if account is None:
        raise NotFound(f"No account with id {account_id}")
    if account.kind == AccountKind.user:
        raise Forbidden(
            f"Account {account_id} is a user, who alone replaces its secret"
        )
    secret = await logic.rotate_secret(conn, account_id)
    op.touch(Resource.account, account_id)
    await commit(conn, op)
    return AccountSecret(secret=secret)
