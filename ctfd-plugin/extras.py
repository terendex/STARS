"""First blood and the help queue, for the real CTF and STARS Classic.

First blood: the first solve of a Hard challenge (one tagged "★★★ Hard") by a
team that isn't hidden or banned (or a user, in users mode), so admins and test
teams never count. Exactly one account takes it — whoever cracks a Hard
challenge first. The projector page announces it when it happens, and Admin
Panel > Statistics shows it with the player who solved it.

Help queue: players press Ask for help on the challenges page, and admins see
the requests on Admin Panel > Help Queue, oldest first. Each team has at most
one open request; asking again updates it. Requests live in the stars_help
table, which this creates the first time CTFd starts with it. CTFd's own Reset
doesn't clear it; the Help Queue page's Clear finished button does.
"""
import calendar
import time

from flask import Blueprint, jsonify, render_template, request

from CTFd.models import Challenges, Solves, Submissions, Tags, Teams, Users, db
from CTFd.utils import get_config
from CTFd.utils.decorators import admins_only, authed_only
from CTFd.utils.scores import get_team_standings, get_user_standings
from CTFd.utils.user import get_current_team, get_current_user

OPEN = ("open", "coming")
LONGEST_MESSAGE = 300


class StarsHelp(db.Model):
    __tablename__ = "stars_help"
    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, nullable=True)
    user_id = db.Column(db.Integer, nullable=True)
    challenge_id = db.Column(db.Integer, nullable=True)
    message = db.Column(db.Text, default="")
    # open: waiting. coming: an organizer is on the way. done, cancelled: over.
    status = db.Column(db.String(16), default="open")
    created = db.Column(db.Integer)
    updated = db.Column(db.Integer)


def teams_mode():
    return get_config("user_mode") == "teams"


def unix(moment):
    return calendar.timegm(moment.utctimetuple()) if moment else None


def first_blood():
    """The first solve of a Hard challenge by a visible account, or None.

    First blood goes to a single account: whoever is first to solve a challenge
    tagged Hard (the "★★★ Hard" difficulty). Hidden and banned accounts (admins,
    test teams) never count, so testing can't take it.
    """
    hard = [row[0] for row in db.session.query(Tags.challenge_id).filter(Tags.value.like("%Hard%")).all()]
    if not hard:
        return None
    Account = Teams if teams_mode() else Users
    owner = Solves.team_id if teams_mode() else Solves.user_id
    row = (
        db.session.query(Solves, Account, Challenges)
        .join(Account, owner == Account.id)
        .join(Challenges, Solves.challenge_id == Challenges.id)
        .filter(Account.hidden.is_(False), Account.banned.is_(False))
        .filter(Solves.challenge_id.in_(hard))
        .order_by(Solves.date.asc(), Solves.id.asc())
        .first()
    )
    if not row:
        return None
    solve, account, challenge = row
    return {
        "id": solve.id,
        "at": unix(solve.date),
        "challenge": challenge.name,
        "category": challenge.category,
        "team": account.name,
        "player": solve.user.name if solve.user else account.name,
    }


def score_matrix():
    """For the admin Score Matrix page: every team (or user) ranked, every
    visible challenge grouped by category, and which challenges each has solved
    or only attempted. Hidden and banned accounts are left out."""
    teams = teams_mode()
    id_attr = "team_id" if teams else "user_id"
    owner = Solves.team_id if teams else Solves.user_id
    sub_owner = Submissions.team_id if teams else Submissions.user_id
    Account = Teams if teams else Users

    challenges = (Challenges.query.filter_by(state="visible")
                  .order_by(Challenges.category, Challenges.value, Challenges.id).all())
    chals = [{"id": c.id, "name": c.name, "category": c.category or "Uncategorised"} for c in challenges]

    # Who solved what, and who only ever got it wrong.
    solved = {}
    for acc_id, ch_id in db.session.query(owner, Solves.challenge_id).all():
        solved.setdefault(acc_id, set()).add(ch_id)
    attempted = {}
    for acc_id, ch_id in (db.session.query(sub_owner, Submissions.challenge_id)
                          .filter(Submissions.type == "incorrect").all()):
        attempted.setdefault(acc_id, set()).add(ch_id)

    # Ranked accounts first, then any visible ones that haven't scored yet.
    standings = get_team_standings() if teams else get_user_standings()
    ranked = [{"id": getattr(row, id_attr), "name": row.name, "score": int(row.score or 0)} for row in standings]
    seen = {row["id"] for row in ranked}
    for account in Account.query.filter_by(hidden=False, banned=False).all():
        if account.id not in seen:
            ranked.append({"id": account.id, "name": account.name, "score": 0})

    rows = []
    for place, account in enumerate(ranked, 1):
        done = solved.get(account["id"], set())
        tried = attempted.get(account["id"], set()) - done
        rows.append({
            "place": place,
            "name": account["name"],
            "score": account["score"],
            "solved": sorted(done),
            "attempted": sorted(tried),
        })

    categories = []
    for chal in chals:
        if chal["category"] not in categories:
            categories.append(chal["category"])
    return {"challenges": chals, "categories": categories, "rows": rows}


def describe(row):
    challenge = Challenges.query.filter_by(id=row.challenge_id).first() if row.challenge_id else None
    team = Teams.query.filter_by(id=row.team_id).first() if row.team_id else None
    user = Users.query.filter_by(id=row.user_id).first() if row.user_id else None
    return {
        "id": row.id,
        "status": row.status,
        "created": row.created,
        "updated": row.updated,
        "message": row.message or "",
        "challenge": f"{challenge.name} · {challenge.category}" if challenge else "",
        "challenge_id": row.challenge_id,
        "team": team.name if team else "",
        "player": user.name if user else "",
    }


def my_request():
    """The current team's (or user's) open request, if any."""
    query = StarsHelp.query.filter(StarsHelp.status.in_(OPEN))
    if teams_mode():
        team = get_current_team()
        if not team:
            return None
        query = query.filter_by(team_id=team.id)
    else:
        query = query.filter_by(user_id=get_current_user().id)
    return query.first()


def queue_position(row):
    waiting = StarsHelp.query.filter_by(status="open").order_by(StarsHelp.created.asc(), StarsHelp.id.asc()).all()
    for number, other in enumerate(waiting, 1):
        if other.id == row.id:
            return number
    return None


def register(app, assets):
    StarsHelp.__table__.create(bind=db.engine, checkfirst=True)
    blueprint = Blueprint("stars_extras", __name__, template_folder="templates")

    # --- First blood ---------------------------------------------------------
    @blueprint.route("/stars/first-blood")
    def public_first_blood():
        # For the projector page: team and challenge only, never the player's name.
        blood = first_blood()
        found = {key: blood[key] for key in ("id", "at", "challenge", "category", "team")} if blood else None
        response = jsonify({"first_blood": found})
        response.headers["Cache-Control"] = "no-store"
        return response

    @blueprint.route("/admin/stars/first-blood")
    @admins_only
    def admin_first_blood():
        start = int(get_config("start") or 0)
        blood = first_blood()
        if blood:
            blood["after_start"] = blood["at"] - start if start and blood["at"] and blood["at"] >= start else None
        return jsonify({"first_blood": blood})

    # --- Score matrix --------------------------------------------------------
    @blueprint.route("/admin/stars-matrix")
    @admins_only
    def matrix_page():
        return render_template("stars_matrix_admin.html", assets=assets)

    @blueprint.route("/admin/stars/matrix")
    @admins_only
    def matrix_json():
        return jsonify(score_matrix())

    # --- Help queue: players --------------------------------------------------
    @blueprint.route("/stars/help", methods=["GET"])
    @authed_only
    def help_mine():
        row = my_request()
        if not row:
            return jsonify({"request": None})
        found = describe(row)
        found["position"] = queue_position(row) if row.status == "open" else None
        return jsonify({"request": found})

    @blueprint.route("/stars/help", methods=["POST"])
    @authed_only
    def help_ask():
        user = get_current_user()
        team = get_current_team() if teams_mode() else None
        if teams_mode() and not team:
            return jsonify({"success": False, "error": "Join a team first."}), 403
        body = request.get_json(silent=True) or {}
        try:
            challenge_id = int(body.get("challenge_id")) if body.get("challenge_id") not in (None, "") else None
        except (TypeError, ValueError):
            challenge_id = None
        if challenge_id is not None and not Challenges.query.filter_by(id=challenge_id, state="visible").first():
            challenge_id = None
        message = str(body.get("message") or "").strip()[:LONGEST_MESSAGE]
        now = int(time.time())

        row = my_request()
        if row:
            # Asking again updates the team's request instead of adding another.
            row.challenge_id, row.message, row.user_id, row.updated = challenge_id, message, user.id, now
        else:
            row = StarsHelp(team_id=team.id if team else None, user_id=user.id, challenge_id=challenge_id,
                            message=message, status="open", created=now, updated=now)
            db.session.add(row)
        db.session.commit()
        found = describe(row)
        found["position"] = queue_position(row) if row.status == "open" else None
        return jsonify({"success": True, "request": found})

    @blueprint.route("/stars/help/cancel", methods=["POST"])
    @authed_only
    def help_cancel():
        row = my_request()
        if row:
            row.status, row.updated = "cancelled", int(time.time())
            db.session.commit()
        return jsonify({"success": True})

    # --- Help queue: admins -------------------------------------------------
    @blueprint.route("/admin/stars-help")
    @admins_only
    def help_queue():
        return render_template("stars_help_admin.html", assets=assets)

    @blueprint.route("/admin/stars-help/list")
    @admins_only
    def help_list():
        active = (StarsHelp.query.filter(StarsHelp.status.in_(OPEN))
                  .order_by(StarsHelp.created.asc(), StarsHelp.id.asc()).all())
        recent = (StarsHelp.query.filter(StarsHelp.status.in_(("done", "cancelled")))
                  .order_by(StarsHelp.updated.desc()).limit(15).all())
        return jsonify({
            "now": time.time(),
            "waiting": sum(1 for row in active if row.status == "open"),
            "active": [describe(row) for row in active],
            "recent": [describe(row) for row in recent],
        })

    @blueprint.route("/admin/stars-help/<int:request_id>", methods=["POST"])
    @admins_only
    def help_update(request_id):
        status = (request.get_json(silent=True) or {}).get("status")
        if status not in ("open", "coming", "done"):
            return jsonify({"success": False, "error": "Status has to be open, coming or done."}), 400
        row = StarsHelp.query.filter_by(id=request_id).first_or_404()
        row.status, row.updated = status, int(time.time())
        db.session.commit()
        return jsonify({"success": True, "request": describe(row)})

    @blueprint.route("/admin/stars-help/clear", methods=["POST"])
    @admins_only
    def help_clear():
        removed = StarsHelp.query.filter(StarsHelp.status.in_(("done", "cancelled"))).delete(synchronize_session=False)
        db.session.commit()
        return jsonify({"success": True, "removed": removed})

    app.register_blueprint(blueprint)
