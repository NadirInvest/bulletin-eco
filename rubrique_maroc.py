"""
MAROC : actualité économique marocaine analysée, à partir des sites officiels.
Sources : Bank Al-Maghrib, Haut-Commissariat au Plan (HCP), Office des changes, Ministère de l'Économie et des Finances,
Ministère de l'Industrie et du Commerce, Ministère de l'Agriculture, Secrétariat général du gouvernement (Bulletin officiel),
Direction générale des impôts.
Fonctionnement : chaque jour, le programme lit la page d'actualités de chaque source, l'IA sélectionne les publications utiles,
le programme lit le texte officiel, puis l'IA rédige une analyse : ce que dit la source, le contexte national et international,
l'impact possible pour les citoyens, des pistes de solution, le cadre juridique cité et les points de vigilance.
Honnêteté : certains sites officiels peuvent refuser les demandes automatiques. L'état de chaque source est affiché sur la page.
Aucune nouvelle clé n'est nécessaire (GEMINI_API_KEY déjà en place).
"""
import re
import json
import html
import time
import datetime
import urllib.parse
import requests
import bulletin
from bulletin import e, page

SORTIE = bulletin.SORTIE
MAX_ARTICLES = 3           # analyses publiées par exécution (respect du quota gratuit)
MAX_LIENS = 80             # liens soumis à l'IA par source
UA = {"User-Agent": "Mozilla/5.0 (compatible; BulletinEco/1.0; +https://nadirinvest.github.io/bulletin-eco/)",
      "Accept-Language": "fr-FR,fr;q=0.9", "Accept": "text/html,application/xhtml+xml"}

# id, nom affiché, page de départ (actualités ou accueil), rôle
SOURCES = [
    ("bam", "Bank Al-Maghrib", "https://www.bkam.ma/fr/Communiques", "Politique monétaire, inflation, change, système bancaire"),
    ("bam2", "Bank Al-Maghrib (actualités)", "https://www.bkam.ma/Actualites", "Actualités et publications de la banque centrale"),
    ("hcp", "Haut-Commissariat au Plan (HCP)", "https://www.hcp.ma/", "Statistiques : prix, emploi, comptes nationaux, démographie"),
    ("oc", "Office des changes", "https://www.oc.gov.ma/", "Échanges extérieurs, balance des paiements, réglementation des changes"),
    ("mef", "Ministère de l'Économie et des Finances", "https://www.finances.gov.ma/", "Finances publiques, loi de finances, dette, réformes"),
    ("mci", "Ministère de l'Industrie et du Commerce", "https://www.mcinet.gov.ma/", "Industrie, commerce, investissement, exportations"),
    ("agri", "Ministère de l'Agriculture", "https://www.agriculture.gov.ma/", "Agriculture, pêche, développement rural, eau et forêts"),
    ("sgg", "Secrétariat général du gouvernement", "https://www.sgg.gov.ma/", "Bulletin officiel : lois, décrets, amendements"),
    ("dgi", "Direction générale des impôts", "https://www.tax.gov.ma/", "Fiscalité : notes circulaires, code général des impôts"),
]
NAV = re.compile(r"^(accueil|contact|plan du site|mentions légales|à propos|english|français|عربية|menu|rechercher|recherche|newsletter|"
                 r"politique de confidentialité|aide|faq|liens utiles|lire la suite|voir plus|tous les communiqués|toutes les actualités)$", re.I)
FICHIER = re.compile(r"\.(jpg|jpeg|png|gif|svg|zip|rar|docx?|xlsx?|pptx?|mp4|mp3)(\?|$)", re.I)

# Rythmes habituels de publication (à titre indicatif)
CALENDRIER = [
    ("Bank Al-Maghrib", "Le Conseil se réunit chaque trimestre (mars, juin, septembre, décembre) pour décider du taux directeur ; rapport sur la politique monétaire à la même fréquence."),
    ("HCP", "Indice des prix à la consommation chaque mois ; situation du marché du travail et comptes nationaux chaque trimestre."),
    ("Office des changes", "Indicateurs des échanges extérieurs chaque mois ; balance des paiements chaque trimestre."),
    ("Ministère de l'Économie et des Finances", "Situation mensuelle des charges et ressources du Trésor ; projet de loi de finances à l'automne."),
    ("Secrétariat général du gouvernement", "Bulletin officiel publié chaque semaine : textes de loi, décrets, arrêtés."),
]

CSS_MAROC = """
.src-tab{width:100%;border-collapse:collapse;font-size:.9rem}
.src-tab td,.src-tab th{padding:8px 6px;border-bottom:1px solid var(--bord);text-align:start;vertical-align:top}
.etat-src{font-size:.74rem;border-radius:999px;padding:2px 10px;border:1px solid var(--bord);white-space:nowrap}
.etat-src.ok{color:var(--hausse);border-color:var(--hausse)}.etat-src.ko{color:var(--baisse);border-color:var(--baisse)}
.source-box{border-inline-start:6px solid #c1272d;background:var(--carte);border-radius:12px;padding:12px 16px;margin:14px 0}
.kg2{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin:8px 0 14px}
.kc2{background:var(--carte);border:1px solid var(--bord);border-radius:12px;padding:10px 12px}
.kc2 small{display:block;color:var(--doux);font-size:.74rem}.kc2 b{display:block;font-size:1.25rem}
"""

TRIAGE = """Voici des liens extraits d'une page du site officiel « @NOM@ » (Maroc).
Choisis les @N@ meilleurs liens (au moins 2 si possible) qui mènent probablement à une actualité, un communiqué, un rapport, une note ou un texte réglementaire à contenu économique, récent et utile aux citoyens et aux entreprises.
Exclus : navigation, pages institutionnelles génériques, contacts, galeries, cérémonies protocolaires, offres d'emploi, marchés publics et communiqués purement techniques ou répétitifs (par exemple les adjudications courantes de bons du Trésor), sauf enjeu économique clair.
Réponds UNIQUEMENT avec un JSON : {"choix": [liste d'identifiants]}.
Liens (id, texte) :
@LIENS@
"""

ARTICLE = """Tu es analyste économique et rédacteur d'un site d'information destiné aux citoyens marocains. Écris en français clair, pédagogique et neutre.
Source officielle : « @NOM@ » ; document : « @TITRE@ ».
Texte de la source (extrait) :
@TEXTE@

Règles strictes :
- « faits » : uniquement ce qui figure dans le texte de la source ; n'invente aucun chiffre, aucune date, aucune loi ni aucun article.
- « contexte », « analyse », « impact » et « pistes » : tu peux t'appuyer sur des connaissances économiques générales, présentées comme éclairage, sans inventer de chiffres ni de textes de loi. Les effets sur les citoyens sont des scénarios possibles (« pourrait », « selon les hypothèses »), jamais des certitudes.
- Ton neutre : aucune opinion politique, aucun jugement sur des personnes ; la critique porte sur les limites, les risques et les points non précisés.
- Si le texte évoque une loi, un décret, un amendement ou une circulaire, résume ce que dit la source dans « cadre_juridique » et rappelle de vérifier le texte officiel (Bulletin officiel) ; sinon laisse « cadre_juridique » vide.
- Si le document n'est pas une actualité économique, financière, réglementaire ou statistique utile (page générique, présentation institutionnelle, cérémonie), réponds uniquement {"pertinent": false}.
- Sinon, réponds UNIQUEMENT avec un JSON valide :
{"pertinent": true, "titre": "titre clair et attractif", "chapeau": "2 à 3 phrases",
"faits": "120 à 180 mots", "contexte": "120 à 180 mots sur l'environnement national et international",
"analyse": "150 à 200 mots", "impact": ["3 à 4 éléments courts, par exemple « Pour les ménages : ... », « Pour les entreprises : ... », seulement si pertinents"],
"pistes": ["3 à 4 pistes concrètes pour les citoyens, les entreprises ou les décideurs, formulées comme des pistes"],
"cadre_juridique": "texte ou chaîne vide", "vigilance": ["2 à 3 points de vigilance ou limites"]}
"""


def nettoyer(t):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.unescape(t or ""))).strip()


def telecharger(url):
    """Télécharge une page ; en cas d'échec, réessaie avec l'adresse sans « www » (ou avec)."""
    variantes = [url]
    h = urllib.parse.urlparse(url)
    alt = h._replace(netloc=h.netloc[4:] if h.netloc.startswith("www.") else "www." + h.netloc).geturl()
    variantes.append(alt)
    derniere = None
    for u in variantes:
        try:
            r = requests.get(u, headers=UA, timeout=40, allow_redirects=True)
            if r.status_code == 200:
                return r.text
            derniere = RuntimeError(f"HTTP {r.status_code}")
        except Exception as erreur:
            derniere = RuntimeError(str(erreur).split("(")[0][:60] or "connexion impossible")
    raise derniere


def liens_de(page_html, base):
    """Liens du même site, avec texte lisible, sans navigation ni fichiers."""
    domaine = urllib.parse.urlparse(base).netloc.replace("www.", "")
    vus, res = set(), []
    for m in re.finditer(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page_html, re.S | re.I):
        href, texte = m.group(1).strip(), nettoyer(m.group(2))
        if len(texte) < 22 or NAV.match(texte) or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urllib.parse.urljoin(base, href)
        if FICHIER.search(url) or urllib.parse.urlparse(url).netloc.replace("www.", "") != domaine or url in vus:
            continue
        vus.add(url)
        res.append({"texte": texte[:160], "url": url})
    return res[:MAX_LIENS]


def texte_de(page_html):
    h = re.sub(r"(?is)<(script|style|nav|header|footer|noscript)[^>]*>.*?</\1>", " ", page_html)
    paragraphes = [nettoyer(p) for p in re.findall(r"(?is)<p[^>]*>(.*?)</p>", h)]
    return " ".join(p for p in paragraphes if len(p) > 50)[:6000]


def charger_json(chemin, defaut):
    try:
        return json.loads(chemin.read_text(encoding="utf-8"))
    except Exception:
        return defaut


MOTS = ["communiqu", "note ", "rapport", "situation", "indicateur", "budget", "loi ", "décret", "projet", "circulaire", "taux", "inflation",
        "croissance", "emploi", "exportation", "importation", "investissement", "réforme", "finances", "fiscal", "impôt", "change", "prix",
        "agricol", "campagne", "récolte", "filière", "bulletin", "amendement", "convention", "dette", "trésor", "commerce", "industri"]


def par_mots_cles(liens, n):
    """Choix de secours sans IA : liens dont le texte contient le plus de mots économiques."""
    notes = sorted(((sum(1 for mot in MOTS if mot in l["texte"].lower()), -i, l) for i, l in enumerate(liens)), reverse=True)
    return [l for score, _i, l in notes if score > 0][:n]


ECHECS_IA = {"n": 0}  # si l'IA échoue deux fois de suite, on passe aux mots-clés pour les sources suivantes (gain de temps)


def choisir(nom, liens, n):
    if not liens:
        return []
    if ECHECS_IA["n"] >= 2:
        return par_mots_cles(liens, n)
    texte = "\n".join(f"{i + 1}. {l['texte']}" for i, l in enumerate(liens))
    prompt = TRIAGE.replace("@NOM@", nom).replace("@N@", str(n)).replace("@LIENS@", texte)
    ids = []
    try:
        res = bulletin.appeler_gemini_json(prompt, minimum_mots=0)
        for i in (res.get("choix", []) if isinstance(res, dict) else res):
            try:
                ids.append(int(str(i).strip().rstrip(".")))
            except ValueError:
                continue
        ECHECS_IA["n"] = 0
    except Exception as erreur:
        ECHECS_IA["n"] += 1
        print(f"    Sélection par l'IA impossible ({str(erreur)[:60]}) : repli sur les mots-clés")
    retenus = [liens[i - 1] for i in ids if 1 <= i <= len(liens)][:n]
    return retenus or par_mots_cles(liens, n)


def rediger(nom, titre, texte):
    prompt = ARTICLE.replace("@NOM@", nom).replace("@TITRE@", titre).replace("@TEXTE@", texte)
    art = bulletin.appeler_gemini_json(prompt, minimum_mots=0)
    if art.get("pertinent") is False:
        return None
    if bulletin.compter_mots(art) < 450:  # analyse trop courte : une seconde demande, en insistant sur le développement
        art2 = bulletin.appeler_gemini_json(prompt + "\n\nATTENTION : ta réponse précédente était trop courte. Développe chaque section "
                                            "(explications, exemples, détails concrets) pour atteindre au moins 450 mots au total.", minimum_mots=0)
        if art2.get("pertinent") is not False and bulletin.compter_mots(art2) > bulletin.compter_mots(art):
            art = art2
    if not art.get("titre") or not art.get("faits") or not art.get("analyse"):
        raise ValueError("réponse de l'IA incomplète")
    return art


def liste(items):
    items = [x for x in items if isinstance(x, str) and x.strip()]
    return "<ul>" + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>" if items else ""


def page_article(art, nom, titre_source, url, date):
    juridique = (f'<div class="bloc"><h3>Cadre juridique et réglementaire</h3><p>{e(art["cadre_juridique"])}</p>'
                 '<p class="note">Résumé indicatif : seul le texte publié au Bulletin officiel fait foi.</p></div>') if art.get("cadre_juridique", "").strip() else ""
    main = (
        f'<span class="tag" style="--c:#c1272d">Maroc · {e(nom)}</span>'
        f'<h2 style="font-size:1.7rem;line-height:1.3;margin:.5rem 0">{e(art["titre"])}</h2>'
        f'<p class="chapeau">{e(art.get("chapeau", ""))}</p>'
        f'<div class="source-box"><b>Source officielle :</b> {e(nom)} · « {e(titre_source)} » · collectée le {e(date)} · '
        f'<a href="{e(url)}" target="_blank" rel="noopener">Ouvrir le document original</a></div>'
        f'<div class="bloc"><h3>Ce que dit la source</h3><p>{e(art.get("faits", ""))}</p></div>'
        f'<div class="bloc"><h3>Contexte national et international</h3><p>{e(art.get("contexte", ""))}</p>'
        '<p class="note">Éclairage fondé sur des connaissances générales, distinct du contenu de la source.</p></div>'
        f'<div class="bloc"><h3>Notre lecture</h3><p>{e(art.get("analyse", ""))}</p></div>'
        f'<div class="bloc"><h3>Ce que cela pourrait changer pour vous</h3>{liste(art.get("impact", []))}'
        '<p class="note">Scénarios possibles, non des prévisions certaines.</p></div>'
        f'<div class="bloc"><h3>Pistes de solution</h3>{liste(art.get("pistes", []))}</div>'
        f'{juridique}'
        f'<div class="bloc"><h3>Points de vigilance</h3>{liste(art.get("vigilance", []))}</div>'
        '<p class="note">Analyse générée par IA à partir du document officiel cité, à titre informatif et pédagogique. '
        'Elle ne constitue ni un avis juridique, ni un conseil fiscal ou financier. Consultez le texte officiel avant toute décision.</p>'
    )
    entete = (f'<h1 class="site">Maroc</h1><p class="sous">Actualité économique marocaine, analysée à partir des sources officielles</p>'
              '<div class="langues"><a href="index.html">Accueil</a><a href="maroc.html">Toutes les analyses</a></div>')
    return page("fr", f"Maroc · {art['titre']}", entete, "", main, description=art.get("chapeau", ""))


def kpis_maroc():
    data = charger_json(SORTIE / "data" / "macro.json", {})
    ligne = next((l for l in data.get("lignes", []) if l.get("iso") == "MAR"), None)
    if not ligne:
        return ""
    cartes = ""
    for cle, titre, suf, d in (("croissance", "Croissance", " %", 1), ("inflation", "Inflation", " %", 1), ("chomage", "Chômage", " %", 1),
                               ("dette", "Dette publique (% PIB)", " %", 0), ("solde", "Solde budgétaire (% PIB)", " %", 1),
                               ("commerce", "Balance commerciale (% PIB)", " %", 1)):
        x = ligne.get(cle)
        if x:
            v = f"{x['v']:,.{d}f}".replace(",", " ").replace(".", ",")
            cartes += f'<div class="kc2"><small>{e(titre)} · {e(x["a"])}</small><b>{v}{suf}</b></div>'
    return (f'<div class="kg2">{cartes}</div><p class="note">Source : FMI et Banque mondiale (année indiquée). '
            '<a href="macro.html">Voir tous les pays</a>.</p>') if cartes else ""


def maj_liste(articles_jour, statuts):
    chemin = SORTIE / "maroc-articles.json"
    existants = charger_json(chemin, [])
    nouveaux = {a["fichier"] for a in articles_jour}
    articles = [a for a in existants if a["fichier"] not in nouveaux] + articles_jour
    articles.sort(key=lambda a: a["date"], reverse=True)
    articles = articles[:200]
    chemin.write_text(json.dumps(articles, ensure_ascii=False, indent=1), encoding="utf-8")
    cartes = "".join(
        f'<a class="carte lien" style="margin-bottom:12px;display:block" href="{e(a["fichier"])}"><span class="tag" style="--c:#c1272d">{e(a["sujet"])}</span> '
        f'<span class="note">{e(a["date"])}</span><h3>{e(a["titre"])}</h3><p>{e(a["chapeau"])}</p></a>' for a in articles[:30])
    lignes = ""
    for id_, nom, url, role in SOURCES:
        s = statuts.get(id_, {})
        etat = s.get("etat", "pas encore consultée")
        cls = "ok" if etat.startswith("accessible") else ("ko" if etat else "")
        lignes += (f'<tr><td><a href="{e(url)}" target="_blank" rel="noopener">{e(nom)}</a><br><span class="note">{e(role)}</span></td>'
                   f'<td><span class="etat-src {cls}">{e(etat)}</span><br><span class="note">{e(s.get("date", ""))}</span></td></tr>')
    cal = "".join(f"<li><b>{e(a)}</b> : {e(b)}</li>" for a, b in CALENDRIER)
    main = (
        '<span class="tag" style="--c:#c1272d">Actualité marocaine</span>'
        '<h2 style="font-size:1.7rem;line-height:1.3;margin:.5rem 0">Le Maroc économique, analysé à partir des sources officielles</h2>'
        '<p class="chapeau">Chaque jour, nous lisons les publications des institutions marocaines, puis nous les expliquons : ce qu\'elles disent, '
        'le contexte national et international, l\'impact possible pour les citoyens et des pistes de solution.</p>'
        f'<h2 class="rubrique" style="--c:#c1272d">Le Maroc en chiffres</h2>{kpis_maroc()}'
        f'<h2 class="rubrique" style="--c:#15508a">Dernières analyses</h2>'
        + (f'<div>{cartes}</div>' if cartes else '<p class="note">Les premières analyses apparaîtront dès que les sources officielles auront été lues avec succès.</p>')
        + '<h2 class="rubrique" style="--c:#7a3cff">Sources officielles suivies</h2><div class="bloc"><div class="scroll"><table class="src-tab">'
        f'<tr><th>Institution</th><th>État de la dernière lecture</th></tr>{lignes}</table></div>'
        '<p class="note">Certains sites officiels peuvent refuser les lectures automatiques : leur état est indiqué ici en toute transparence.</p></div>'
        f'<h2 class="rubrique" style="--c:#2f9e44">Rythme habituel des publications</h2><div class="bloc"><ul>{cal}</ul>'
        '<p class="note">Indication générale : les calendriers officiels font foi.</p></div>'
        '<div class="bloc"><h3>Notre démarche</h3><p>Nous ne remplaçons pas les institutions : nous les lisons pour vous, nous citons toujours la source et le document original, '
        'et nous distinguons ce que dit le texte officiel de notre éclairage. Les analyses sont générées avec l\'aide de l\'IA et restent indicatives ; '
        'elles ne constituent pas un avis juridique, fiscal ou financier.</p></div>'
    )
    entete = ('<h1 class="site">Maroc</h1><p class="sous">Actualité économique marocaine, analysée à partir des sources officielles</p>'
              '<div class="langues"><a href="index.html">Accueil</a><a href="programme.html">Programme</a></div>')
    (SORTIE / "maroc.html").write_text(
        page("fr", "Maroc · Actualité économique analysée · Le Bulletin Économique", entete, "", main,
             description="Actualité économique marocaine analysée à partir de Bank Al-Maghrib, du HCP, de l'Office des changes et des ministères."),
        encoding="utf-8")


def main():
    SORTIE.mkdir(exist_ok=True)
    (SORTIE / "data").mkdir(parents=True, exist_ok=True)
    bulletin.CSS = bulletin.CSS + CSS_MAROC
    date = datetime.date.today().isoformat()
    vus = charger_json(SORTIE / "data" / "maroc-vus.json", [])
    statuts = charger_json(SORTIE / "data" / "maroc-sources.json", {})
    candidats = []
    for id_, nom, url, _role in SOURCES:
        try:
            liens = liens_de(telecharger(url), url)
            statuts[id_] = {"etat": f"accessible ({len(liens)} liens lus)" if liens else "accessible, aucun lien exploitable", "date": date}
            print(f"  {nom} : {statuts[id_]['etat']}")
            choisis = choisir(nom, [l for l in liens if l["url"] not in vus], 2)
            print(f"    {len(choisis)} publication(s) retenue(s) : " + " | ".join(c["texte"][:50] for c in choisis))
            candidats += [(id_, nom, c) for c in choisis]
            time.sleep(4)
        except Exception as erreur:
            statuts[id_] = {"etat": f"non accessible ({str(erreur)[:60]})", "date": date}
            print(f"  {nom} : {statuts[id_]['etat']}")
    publies = []
    for id_, nom, c in candidats:
        if len(publies) >= MAX_ARTICLES:
            break
        try:
            texte = texte_de(telecharger(c["url"]))
            vus.append(c["url"])
            if len(texte) < 400:
                print(f"  Texte trop court, ignoré : {c['texte'][:60]}")
                continue
            art = rediger(nom, c["texte"], texte)
            if art is None:
                print(f"  Jugé non pertinent par l'IA, ignoré : {c['texte'][:60]}")
                continue
            fichier = f"maroc-{date}-{id_}-{len(publies) + 1}.html"
            (SORTIE / fichier).write_text(page_article(art, nom, c["texte"], c["url"], date), encoding="utf-8")
            publies.append({"fichier": fichier, "date": date, "sujet": nom, "titre": art["titre"], "chapeau": art.get("chapeau", "")})
            print(f"  Publié : {fichier} ({bulletin.compter_mots(art)} mots)")
            time.sleep(8)
        except Exception as erreur:
            print(f"  Échec pour « {c['texte'][:50]} » : {erreur}")
    (SORTIE / "data" / "maroc-vus.json").write_text(json.dumps(vus[-500:], ensure_ascii=False), encoding="utf-8")
    (SORTIE / "data" / "maroc-sources.json").write_text(json.dumps(statuts, ensure_ascii=False), encoding="utf-8")
    maj_liste(publies, statuts)
    bulletin.enregistrer_rubrique("maroc", "Maroc", "actualité économique marocaine analysée : sources officielles, lois, impacts pour les citoyens et pistes de solution",
                                  "maroc.html", "#c1272d")
    bulletin.construire_index()
    print(f"Publié : maroc.html ({len(publies)} nouvelle(s) analyse(s))")


if __name__ == "__main__":
    main()
