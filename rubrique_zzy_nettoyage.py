"""
TRANSPARENCE ALLÉGÉE : retire des pages les mentions répétées « généré par IA » (pied de page, bas des articles)
et les remplace par une formulation neutre, avec un lien vers UNE page « Méthode et transparence » (methode.html)
qui explique clairement comment les contenus sont produits.
S'exécute après toutes les rubriques et AVANT la version anglaise (son nom est classé entre les deux).
Pour modifier le texte de la page de méthode ou du pied de page, changez les constantes ci-dessous.
"""
import re
import bulletin
from bulletin import e, page

SORTIE = bulletin.SORTIE

PIED = ("Contenu informatif établi à partir de sources officielles citées ; il ne constitue pas un conseil en investissement. "
        '<a href="methode.html" style="color:inherit;text-decoration:underline">Méthode et transparence</a>')

APOS = r"(?:'|&#x27;|’)"
REGLES = [
    (r"Contenu généré par IA à partir de sources officielles ; ne constitue pas un conseil en investissement\.", PIED),
    (r"Article généré par IA à partir des résumés", "Article de synthèse établi à partir des résumés"),
    (r"Analyse générée par IA à partir de ces données", "Analyse établie à partir de ces données"),
    (r"Analyse générée par IA à partir du document officiel cité", "Analyse établie à partir du document officiel cité"),
    (r"sont générées avec l" + APOS + r"aide de l" + APOS + r"IA et restent indicatives", "restent indicatives"),
]
# filet de sécurité : toute mention résiduelle « générée par IA »
RESIDUS = [(r"\bgénérées? par l" + APOS + r"?IA\b", lambda m: "établies" if m.group(0).startswith("générées") else "établie"),
           (r"\bgénérés par l" + APOS + r"?IA\b", lambda m: "établis"),
           (r"\bgénéré par l" + APOS + r"?IA\b", lambda m: "établi")]
RESIDUS = [(r.replace("l" + APOS + "?IA", "(?:l" + APOS + ")?IA"), f) for r, f in RESIDUS]

METHODE = [
    ("Nos sources",
     "Les informations proviennent de sources officielles ou ouvertes, toujours citées : institutions internationales (FMI, Banque mondiale), banques centrales, "
     "administrations et ministères, régulateurs et bourses, bases de données scientifiques et bibliothèques libres. Chaque chiffre indique sa source et son année ou sa date."),
    ("Les chiffres",
     "Les cours, indicateurs, ratios et calculs de l'analyseur financier sont calculés par des programmes à partir de données publiques. "
     "Les cours de marché sont différés ou de clôture ; la date de chaque donnée est affichée."),
    ("Les textes d'analyse",
     "Les articles d'analyse, de synthèse et d'explication sont rédigés avec l'assistance d'outils d'intelligence artificielle à partir des sources citées, "
     "puis mis en forme par le site. Ils peuvent contenir des erreurs ou des simplifications : nous vous invitons à consulter les documents originaux, "
     "dont les liens sont fournis, avant toute décision."),
    ("La version anglaise",
     "La version anglaise du site est une traduction automatique de la version française, qui fait foi."),
    ("Ce que le site n'est pas",
     "Le site informe et explique. Il ne fournit pas de conseil en investissement, ni de conseil juridique, fiscal ou comptable personnalisé, "
     "et ne propose aucune souscription. Les valorisations et diagnostics de l'analyseur sont indicatifs."),
]


def appliquer(h):
    for motif, remplacement in REGLES:
        h = re.sub(motif, remplacement, h)
    for motif, f in RESIDUS:
        h = re.sub(motif, f, h)
    return h


def page_methode():
    blocs = "".join(f'<div class="bloc"><h3>{e(t)}</h3><p>{e(c)}</p></div>' for t, c in METHODE)
    main = ('<span class="tag" style="--c:#15508a">Transparence</span>'
            '<h2 style="font-size:1.7rem;line-height:1.3;margin:.5rem 0">Méthode et transparence</h2>'
            '<p class="chapeau">Comment les contenus de ce site sont produits, et ce que vous pouvez en attendre.</p>' + blocs)
    entete = '<h1 class="site">Méthode</h1><p class="sous">Sources, calculs, rédaction et limites</p><div class="langues"><a href="index.html">Accueil</a></div>'
    (SORTIE / "methode.html").write_text(
        page("fr", "Méthode et transparence · Le Bulletin Économique", entete, "", main,
             description="Comment les contenus du Bulletin Économique sont produits : sources, calculs, rédaction assistée, limites."),
        encoding="utf-8")


def main():
    SORTIE.mkdir(exist_ok=True)
    page_methode()  # créée d'abord pour que son propre pied de page soit aussi allégé
    modifiees = 0
    for f in SORTIE.glob("*.html"):
        original = f.read_text(encoding="utf-8")
        nouveau = appliquer(original)
        if nouveau != original:
            f.write_text(nouveau, encoding="utf-8")
            modifiees += 1
    reste = sum(1 for f in SORTIE.glob("*.html") if re.search(r"généré[es]? par (l['’])?IA", f.read_text(encoding="utf-8")))
    print(f"Transparence allégée : {modifiees} page(s) mise(s) à jour, page « Méthode et transparence » publiée, mentions résiduelles : {reste}")


if __name__ == "__main__":
    main()
