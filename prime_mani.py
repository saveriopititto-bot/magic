"""Simulatore di prime mani per Affinity bianco-blu (Pauper).

Uso:
  python prime_mani.py                  confronta tutte le liste
  python prime_mani.py --mani 5         mostra 5 mani di esempio della lista TORNEO
  python prime_mani.py --n 50000        piu' partite (piu' preciso, piu' lento)
  python prime_mani.py --pesca          giochi per secondo (peschi al turno 1)

Per provare una modifica, aggiungi una voce a LISTE.

Semplificazioni: avversario fermo (nessun bloccante, nessuna rimozione),
Stella Cromatica e Welding Jar contano solo come artefatti, Steelfin Whale
non sfrutta la sua abilita' di stapparsi, le scelte di gioco sono una regola semplice.
I danni servono a CONFRONTARE liste, non a prevedere partite vere.
"""
import argparse
import random
import re
from collections import Counter
from math import comb, sqrt

# nome: (costo generico, colore richiesto, affinita', artefatto, forza)
# forza None = non e' una creatura
MAGIE = {
    "Gingerbrute":         (1, "",   False, True,  1),
    "Ornithopter":         (0, "",   False, True,  0),
    "Thraben Inspector":   (0, "W",  False, False, 1),
    "Novice Inspector":    (0, "W",  False, False, 1),
    "Frogmite":            (4, "",   True,  True,  2),
    "Myr Enforcer":        (7, "",   True,  True,  4),
    "Aerocustode Fosco":   (5, "U",  True,  False, 3),
    "Steelfin Whale":      (5, "U",  True,  False, 3),
    "Scultrice di Eterium": (1, "U", False, True,  1),
    "Thoughtcast":         (4, "U",  True,  False, None),
    "Reverse Engineer":    (3, "UU", False, False, None),
    "Reliquia Criogenica": (1, "U",  False, True,  None),
    "Stella Cromatica":    (1, "",   False, True,  None),
    "Welding Jar":         (0, "",   False, True,  None),
    "Bone Saw":            (0, "",   False, True,  None),
}
# nome: (colori, artefatto, entra tappata)
TERRE = {
    "Sede del Sinodo":   ("U",  True,  False),
    "Antro Antico":      ("W",  True,  False),
    "Ponte di Marelama": ("WU", True,  True),
    "Roccaforte":        ("",   True,  False),
    "Isola":             ("U",  False, False),
    "Pianura":           ("W",  False, False),
}
PESCA = {"Thoughtcast": 2, "Reverse Engineer": 3, "Reliquia Criogenica": 1}
INSPECTOR = {"Thraben Inspector", "Novice Inspector"}

FOTO = {
    "Gingerbrute": 4, "Ornithopter": 4, "Thraben Inspector": 4,
    "Novice Inspector": 4, "Frogmite": 4, "Myr Enforcer": 4,
    "Thoughtcast": 4, "Reverse Engineer": 4, "Stella Cromatica": 4,
    "Welding Jar": 4, "Bone Saw": 3,
    "Sede del Sinodo": 4, "Ponte di Marelama": 4, "Roccaforte": 4,
    "Antro Antico": 3, "Isola": 1, "Pianura": 1,
}
TORNEO = {
    "Gingerbrute": 4, "Ornithopter": 2, "Thraben Inspector": 4,
    "Novice Inspector": 4, "Frogmite": 4, "Myr Enforcer": 4,
    "Aerocustode Fosco": 4, "Steelfin Whale": 3, "Scultrice di Eterium": 3,
    "Thoughtcast": 4, "Reverse Engineer": 2, "Reliquia Criogenica": 3,
    "Bone Saw": 2,
    "Sede del Sinodo": 4, "Ponte di Marelama": 4, "Roccaforte": 2,
    "Antro Antico": 4, "Isola": 2, "Pianura": 1,
}


def variante(lista, diff):
    """Copia una lista applicando differenze, es. {"Bone Saw": -2, "Ornithopter": 2}."""
    nuova = Counter(lista)
    for carta, d in diff.items():
        nuova[carta] += d
    return {c: q for c, q in nuova.items() if q > 0}


LISTE = {
    "FOTO": FOTO,
    "TORNEO": TORNEO,
    "4 Ornithopter, 0 Bone Saw": variante(TORNEO, {"Ornithopter": 2, "Bone Saw": -2}),
    "3 Roccaforte, 1 Isola": variante(TORNEO, {"Roccaforte": 1, "Isola": -1}),
    "18 terre (+Roccaforte, -Reverse)": variante(TORNEO, {"Roccaforte": 1, "Reverse Engineer": -1}),
    "19 terre (+2 Roccaforte, -2 Reverse)": variante(TORNEO, {"Roccaforte": 2, "Reverse Engineer": -2}),
}

# nomi inglesi delle carte che qui sono in italiano
INGLESE = {
    "Somber Hoverguard": "Aerocustode Fosco",
    "Etherium Sculptor": "Scultrice di Eterium",
    "Cryogen Relic": "Reliquia Criogenica",
    "Chromatic Star": "Stella Cromatica",
    "Seat of the Synod": "Sede del Sinodo",
    "Ancient Den": "Antro Antico",
    "Razortide Bridge": "Ponte di Marelama",
    "Darksteel Citadel": "Roccaforte",
    "Island": "Isola",
    "Plains": "Pianura",
}
NOMI_NOTI = {c.casefold(): c for c in [*MAGIE, *TERRE]}
NOMI_NOTI.update({en.casefold(): it for en, it in INGLESE.items()})


def leggi_mazzo(testo):
    """Legge un mazzo in formato testo (Arena, MTGO, Moxfield...): "4 Carta" per riga.

    Restituisce (lista, righe ignorate). La sideboard viene saltata: inizia con
    un'intestazione "Sideboard", con "SB:", o con una riga vuota dopo almeno 60 carte.
    Le carte che il modello non conosce restano nella lista con il loro nome.
    """
    lista, ignorate, side = Counter(), [], False
    for riga in testo.splitlines():
        riga = riga.strip()
        if not riga:
            side = side or sum(lista.values()) >= 60
            continue
        titolo = re.sub(r"\(\d+\)$", "", riga.strip("/#[]: ")).strip(" :").casefold()
        if titolo in ("sideboard", "side", "maybeboard"):
            side = True
            continue
        if titolo in ("deck", "mazzo", "main", "maindeck", "mainboard", "main deck"):
            side = False
            continue
        if side or riga.startswith(("//", "#")) or riga.upper().startswith("SB:"):
            continue
        m = re.match(r"(\d+)\s*[xX]?\s+(.+)", riga)
        copie, nome = (int(m[1]), m[2]) if m else (1, riga)
        # via edizione, numero e foil: "Frogmite (MRD) 172 *F*"
        nome = re.sub(r"\s+[(\[][A-Za-z0-9_]{2,6}[)\]].*$|\s+\*\w+\*$", "", nome).strip()
        noto = NOMI_NOTI.get(nome.casefold())
        if not m and not noto:
            ignorate.append(riga)
        elif copie:
            lista[noto or nome] += copie
    return dict(lista), ignorate


class Partita:
    def __init__(self, mano, mazzo):
        self.mano, self.mazzo = list(mano), list(mazzo)
        self.terre = []          # [nome, stappata]
        self.creature = []       # [nome, puo' attaccare]
        self.altri = Counter()   # artefatti non creatura
        self.artefatti_tappati = 0
        self.seghe_attive = 0
        self.danni = 0
        self.prova = False       # True = simulazione ipotetica: non pesca

    def copia(self):
        p = Partita(self.mano, [])
        p.terre = [t[:] for t in self.terre]
        p.creature = [c[:] for c in self.creature]
        p.altri = self.altri.copy()
        p.prova = True
        return p

    def pesca(self, k):
        if not self.prova:
            for _ in range(min(k, len(self.mazzo))):
                self.mano.append(self.mazzo.pop())

    def artefatti(self):
        return (sum(TERRE[t][1] for t, _ in self.terre)
                + sum(MAGIE[c][3] for c, _ in self.creature)
                + sum(self.altri.values()))

    def generico(self, carta):
        gen, _, affinita, artefatto, _ = MAGIE[carta]
        if affinita:
            gen -= self.artefatti()
        if artefatto:
            gen -= sum(c == "Scultrice di Eterium" for c, _ in self.creature)
        return max(0, gen)

    def terre_per(self, gen, colori):
        """Indici delle terre da tappare, oppure None se non si puo' pagare."""
        libere = [i for i, (_, ok) in enumerate(self.terre) if ok]
        scelte = []
        for col in colori:
            adatte = [i for i in libere if col in TERRE[self.terre[i][0]][0]]
            if not adatte:
                return None
            i = min(adatte, key=lambda j: len(TERRE[self.terre[j][0]][0]))
            scelte.append(i)
            libere.remove(i)
        if len(libere) < gen:
            return None
        libere.sort(key=lambda j: len(TERRE[self.terre[j][0]][0]))
        return scelte + libere[:gen]

    def paga(self, indici):
        for i in indici:
            self.terre[i][1] = False

    def opzioni(self):
        out = []
        for carta in set(self.mano):
            if carta not in MAGIE:
                continue
            gen, improvvisa = self.generico(carta), 0
            if carta == "Reverse Engineer":
                corpi = (sum(self.altri.values()) - self.altri["Indizio"]
                         + sum(MAGIE[c][3] and pronta for c, pronta in self.creature)
                         - self.artefatti_tappati)
                improvvisa = min(gen, max(0, corpi))
                gen -= improvvisa
            terre = self.terre_per(gen, MAGIE[carta][1])
            if terre is not None:
                out.append((len(terre), -(MAGIE[carta][4] or 0), carta, terre, improvvisa))
        return sorted(out)

    def lancia_tutto(self):
        while True:
            op = self.opzioni()
            if not op:
                break
            _, _, carta, terre, improvvisa = op[0]
            self.paga(terre)
            self.artefatti_tappati += improvvisa
            self.mano.remove(carta)
            if MAGIE[carta][4] is not None:
                self.creature.append([carta, carta == "Gingerbrute"])
                if carta in INSPECTOR:
                    self.altri["Indizio"] += 1
            elif MAGIE[carta][3]:
                self.altri[carta] += 1
            self.pesca(PESCA.get(carta, 0))

    def scegli_terra(self):
        candidate = sorted(c for c in set(self.mano) if c in TERRE)
        migliore, voto_max = None, None
        gia = set("".join(TERRE[t][0] for t, _ in self.terre))
        for c in candidate:
            p = self.copia()
            p.mano.remove(c)
            p.terre.append([c, not TERRE[c][2]])
            prima = len(p.mano)
            p.lancia_tutto()
            forza = sum(MAGIE[x][4] for x, _ in p.creature)
            voto = (forza + 0.8 * (prima - len(p.mano)) + 0.4 * p.artefatti()
                    + 0.7 * len(set(TERRE[c][0]) - gia))
            if voto_max is None or voto > voto_max:
                migliore, voto_max = c, voto
        return migliore

    def turno(self, pesca):
        for t in self.terre:
            t[1] = True
        for c in self.creature:
            c[1] = True
        self.artefatti_tappati = 0
        if pesca:
            self.pesca(1)
        terra = self.scegli_terra()
        if terra:
            self.mano.remove(terra)
            self.terre.append([terra, not TERRE[terra][2]])
        self.lancia_tutto()
        attaccanti = [c for c, pronta in self.creature if pronta]
        while attaccanti and self.seghe_attive < self.altri["Bone Saw"]:
            terre = self.terre_per(1, "")
            if terre is None:
                break
            self.paga(terre)
            self.seghe_attive += 1
        self.danni += sum(MAGIE[c][4] for c in attaccanti)
        if attaccanti:
            self.danni += self.seghe_attive
        while self.altri["Indizio"]:          # mana avanzato: rompi un indizio
            terre = self.terre_per(2, "")
            if terre is None:
                break
            self.paga(terre)
            self.altri["Indizio"] -= 1
            self.pesca(1)


def tenibile(mano):
    terre = [c for c in mano if c in TERRE]
    colori = set("".join(TERRE[t][0] for t in terre))
    presto = [c for c in mano if c in MAGIE and MAGIE[c][0] + len(MAGIE[c][1]) <= 2
              and set(MAGIE[c][1]) <= colori]
    return 2 <= len(terre) <= 5 and bool(colori) and bool(presto)


def scarta_in_fondo(mano, k):
    mano = list(mano)
    for _ in range(k):
        terre = [c for c in mano if c in TERRE]
        if len(terre) > 3:
            via = min(terre, key=lambda t: len(TERRE[t][0]))
        else:
            altre = [c for c in mano if c in MAGIE] or mano
            via = max(altre, key=lambda c: MAGIE[c][0] + len(MAGIE[c][1]) if c in MAGIE else 0)
        mano.remove(via)
    return mano


def mano_iniziale(carte, rng):
    """Mulligan 'London': peschi sempre 7, poi rimetti in fondo. Ci si ferma a 5."""
    for mull in range(3):
        rng.shuffle(carte)
        prima = carte[:7]
        if mull == 0:
            sette = list(prima)
        if tenibile(prima) or mull == 2:
            return sette, scarta_in_fondo(prima, mull), carte[7:], mull


def simula(lista, n, seme, secondo):
    carte = [c for c, q in lista.items() for _ in range(q)]
    if len(carte) != 60:
        raise ValueError(f"La lista ha {len(carte)} carte, non 60")
    rng = random.Random(seme)
    r = Counter()
    terre7, d4, uccisione = Counter(), [], Counter()
    for _ in range(n):
        sette, mano, mazzo, mull = mano_iniziale(carte, rng)
        terre7[sum(c in TERRE for c in sette)] += 1
        r["bianco7"] += any(c in ("Antro Antico", "Pianura") for c in sette)
        r["mull"] += mull > 0
        p = Partita(mano, mazzo)
        for t in range(1, 11):
            p.turno(pesca=secondo or t > 1)
            nomi = {c for c, _ in p.creature}
            if t == 1:
                r["insp1"] += bool(nomi & INSPECTOR)
            if t == 2:
                r["frog2"] += bool(nomi & {"Frogmite", "Myr Enforcer"})
            if t == 3:
                r["grosso3"] += bool(nomi & {"Myr Enforcer", "Aerocustode Fosco", "Steelfin Whale"})
            if t == 4:
                d4.append(p.danni)
            if p.danni >= 20 and t >= 4:
                uccisione[t] += 1
                break
        else:
            uccisione[11] += 1
    media = sum(d4) / n
    err = 1.96 * sqrt(sum((x - media) ** 2 for x in d4) / (n - 1) / n)
    return dict(r=r, n=n, terre7=terre7, d4=media, err=err,
                entro5=sum(q for t, q in uccisione.items() if t <= 5) / n,
                turno=sum(t * q for t, q in uccisione.items()) / n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--seme", type=int, default=1)
    ap.add_argument("--pesca", action="store_true", help="giochi per secondo")
    ap.add_argument("--mani", type=int, default=0, help="mostra N mani di esempio")
    a = ap.parse_args()

    if a.mani:
        rng = random.Random(a.seme)
        carte = [c for c, q in TORNEO.items() for _ in range(q)]
        for i in range(a.mani):
            rng.shuffle(carte)
            print(f"{i + 1}. {'TIENI   ' if tenibile(carte[:7]) else 'MULLIGAN'} "
                  + ", ".join(sorted(carte[:7], key=lambda c: c in MAGIE)))
        return

    print(f"{a.n} partite per lista, giochi per {'secondo' if a.pesca else 'primo'}\n")
    for nome, lista in LISTE.items():
        x = simula(lista, a.n, a.seme, a.pesca)
        pc = lambda k: f"{100 * x['r'][k] / a.n:5.1f}%"
        w = lista.get("Antro Antico", 0) + lista.get("Pianura", 0)
        esatta = 100 * (1 - comb(60 - w, 7) / comb(60, 7))
        print(f"== {nome}")
        print("  terre nelle prime 7:       " + "  ".join(
            f"{k}:{100 * x['terre7'][k] / a.n:.0f}%" for k in range(8)))
        print(f"  mulligan                   {pc('mull')}")
        print(f"  bianco stappato nelle 7    {pc('bianco7')}  (formula esatta {esatta:.1f}%)")
        print(f"  Inspector al turno 1       {pc('insp1')}")
        print(f"  Frogmite/Enforcer entro T2 {pc('frog2')}")
        print(f"  Enforcer/Aero/Balena T3    {pc('grosso3')}")
        print(f"  danni medi entro T4        {x['d4']:5.2f} +/- {x['err']:.2f}")
        print(f"  20 danni entro T5          {100 * x['entro5']:5.1f}%")
        print(f"  turno medio dei 20 danni   {x['turno']:5.2f}\n")


if __name__ == "__main__":
    main()
