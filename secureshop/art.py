"""Pictures for the sample catalogue, drawn from a fixed set of shapes (no image files)."""
from flask import Blueprint, Response, abort, url_for

from .demo_data import CATALOG

bp = Blueprint("art", __name__, url_prefix="/art")

INK, RED, BLUE, PALE = "#1f2025", "#7d0f16", "#16294a", "#d5d5d8"
BACKGROUNDS = ["#e6e5e1", "#e1e2e6", "#e8e1e0", "#dfe3ea"]
ACCENTS = [RED, BLUE]

# {a} is replaced with the accent colour of the product.
SHAPES = {
    "hoodie": '<path d="M78 46L50 62 34 126h22l14-40v50h60V86l14 40h22l-16-64-28-16z"/><path d="M100 14c-24 0-32 20-24 36l24 16 24-16c8-16 0-36-24-36z"/><path d="M100 28c-12 0-17 11-12 20l12 9 12-9c5-9 0-20-12-20z" fill="{a}"/><path d="M82 100h36l6 22H76z" fill="{a}"/><path d="M93 66v20M107 66v20" stroke="#d5d5d8"/>',
    "tee": '<path d="M72 30l16-6c4 12 20 12 24 0l16 6 26 24-18 18-10-8v62H74V64l-10 8-18-18z"/><circle cx="100" cy="76" r="11" fill="{a}"/>',
    "cap": '<path d="M52 92c0-62 96-62 96 0z"/><path d="M52 92h96c22 0 30 10 30 16-26-8-56-8-126-4z" fill="{a}"/><circle cx="100" cy="46" r="5"/>',
    "socks": '<path d="M70 24h26v62l-22 34c-12 14-34-2-24-16l20-26z"/><path d="M112 24h26v62l-22 34c-12 14-34-2-24-16l20-26z"/><path d="M70 36h26M112 36h26" stroke="{a}" stroke-width="7"/>',
    "bag": '<path d="M78 40c0-26 44-26 44 0" fill="none" stroke-width="8"/><rect x="56" y="40" width="88" height="90" rx="18"/><rect x="72" y="80" width="56" height="34" rx="8" fill="{a}"/>',
    "bottle": '<rect x="86" y="18" width="28" height="16" rx="3" fill="{a}"/><path d="M82 34h36l8 20v70a10 10 0 0 1-10 10H84a10 10 0 0 1-10-10V54z"/><path d="M74 78h52v26H74z" fill="{a}"/>',
    "book": '<path d="M58 22h76a8 8 0 0 1 8 8v98H66a10 10 0 0 1-8-10z"/><path d="M66 128a9 9 0 0 1 0-18h76" fill="none" stroke="#d5d5d8"/><path d="M76 42h48M76 56h34" stroke="{a}" stroke-width="7"/>',
    "key": '<rect x="42" y="58" width="94" height="44" rx="14"/><rect x="136" y="68" width="30" height="24" fill="#d5d5d8"/><circle cx="72" cy="80" r="11" fill="{a}"/><circle cx="42" cy="80" r="5" fill="#d5d5d8"/>',
    "board": '<rect x="48" y="36" width="104" height="80" rx="6" fill="{a}"/><rect x="80" y="58" width="40" height="36"/><path d="M60 36v-12M76 36v-12M92 36v-12M108 36v-12M60 128v-12M76 128v-12M92 128v-12M108 128v-12"/><circle cx="136" cy="50" r="5" fill="#d5d5d8"/>',
    "cable": '<path d="M52 40c60 0 0 70 60 70s10-70 36-60" fill="none" stroke-width="7" stroke="{a}"/><rect x="30" y="30" width="24" height="20" rx="4"/><rect x="142" y="36" width="24" height="20" rx="4"/>',
    "mouse": '<rect x="68" y="28" width="64" height="98" rx="32"/><path d="M100 28v34M68 68h64" fill="none" stroke="#d5d5d8"/><rect x="95" y="40" width="10" height="18" rx="5" fill="{a}"/>',
    "headphones": '<path d="M54 92V76a46 46 0 0 1 92 0v16" fill="none" stroke-width="10"/><rect x="42" y="82" width="28" height="44" rx="12" fill="{a}"/><rect x="130" y="82" width="28" height="44" rx="12" fill="{a}"/>',
    "monitor": '<rect x="36" y="26" width="128" height="82" rx="6"/><rect x="44" y="34" width="112" height="66" fill="{a}"/><path d="M88 108l-4 20h32l-4-20M70 130h60" fill="none" stroke-width="6"/>',
    "lamp": '<path d="M66 130h56M94 130L76 78l38-40" fill="none" stroke-width="8"/><path d="M104 24l42 22-18 30-40-26z" fill="{a}"/><circle cx="76" cy="78" r="7"/>',
    "notebook": '<rect x="60" y="22" width="86" height="108" rx="6"/><path d="M52 38h18M52 58h18M52 78h18M52 98h18M52 116h18" stroke="#8d8e97" stroke-width="6"/><rect x="84" y="44" width="46" height="26" fill="{a}"/>',
    "pen": '<path d="M52 118l8-28 70-70 20 20-70 70z"/><path d="M116 34l20 20" stroke="#d5d5d8"/><path d="M52 118l8-28 20 20z" fill="{a}"/>',
    "poster": '<rect x="58" y="18" width="84" height="116" fill="#f4f2ee"/><rect x="68" y="30" width="64" height="56" fill="{a}"/><path d="M68 100h64M68 114h44" stroke-width="7"/>',
    "drive": '<rect x="56" y="52" width="68" height="52" rx="10" fill="{a}"/><rect x="124" y="62" width="30" height="32" fill="#d5d5d8"/><path d="M134 72h8M134 84h8"/><circle cx="74" cy="78" r="6"/>',
    "cover": '<rect x="40" y="56" width="120" height="44" rx="12"/><circle cx="78" cy="78" r="13" fill="{a}"/><rect x="100" y="66" width="44" height="24" rx="6" fill="#d5d5d8"/>',
    "router": '<path d="M62 84V30M138 84V30" stroke-width="7"/><rect x="40" y="82" width="120" height="40" rx="8"/><path d="M58 102h6M78 102h6M98 102h6" stroke="{a}" stroke-width="7"/><path d="M84 44c8-10 24-10 32 0" fill="none" stroke="{a}"/>',
}


def art_url(name):
    for index, item in enumerate(CATALOG):
        if item[0] == name:
            return url_for("art.picture", shape=item[4], tone=index % 8)
    return None


@bp.route("/<shape>-<int:tone>.svg")
def picture(shape, tone):
    if shape not in SHAPES or tone > 7:
        abort(404)
    body = SHAPES[shape].replace("{a}", ACCENTS[tone % 2])
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 150">'
           f'<rect width="200" height="150" fill="{BACKGROUNDS[tone // 2]}"/>'
           f'<g fill="{INK}" stroke="{INK}" stroke-width="3" stroke-linejoin="round" '
           f'stroke-linecap="round">{body}</g></svg>')
    reply = Response(svg, mimetype="image/svg+xml")
    reply.cache_control.public = True
    reply.cache_control.max_age = 86400
    return reply
