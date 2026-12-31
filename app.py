"""App Streamlit per provare le prime mani. Richiede prime_mani.py nella stessa cartella."""
import random
from collections import Counter

import pandas as pd
import streamlit as st

import prime_mani as pm

st.set_page_config(page_title="Prime mani Affinity", page_icon="🃏")
st.title("Prime mani – Affinity bianco-blu")

CARTE = list(pm.MAGIE) + list(pm.TERRE)
NOMI = list(pm.LISTE)
PREDEFINITA = next((i for i, n in enumerate(NOMI) if n.startswith("19 terre")), 0)
BASE = {"Isola", "Pianura", "Palude", "Montagna", "Foresta",
        "Island", "Plains", "Swamp", "Mountain", "Forest"}


def decodifica(dati):
    if dati.startswith((b"\xff\xfe", b"\xfe\xff")):
        return dati.decode("utf-16", errors="replace")
    try:
        return dati.decode("utf-8-sig")
    except UnicodeDecodeError:
        return dati.decode("cp1252", errors="replace")


@st.cache_data(show_spinner=False, max_entries=50)
def calcola(voci, n, secondo):
    x = pm.simula(dict(voci), n, 1, secondo)
    r = x["r"]
    return {
        "Mulligan %": 100 * r["mull"] / n,
        "Inspector al turno 1 %": 100 * r["insp1"] / n,
        "Frogmite/Enforcer entro turno 2 %": 100 * r["frog2"] / n,
        "Enforcer/Aerocustode/Balena entro turno 3 %": 100 * r["grosso3"] / n,
        "Danni medi entro turno 4": x["d4"],
        "20 danni entro turno 5 %": 100 * x["entro5"],
    }


def voci(lista):
    return tuple(sorted((c, int(q)) for c, q in lista.items() if q > 0))


file = st.file_uploader(
    "Carica un mazzo (.txt)", type="txt",
    help="Una carta per riga, es. «4 Frogmite». Vanno bene i nomi inglesi e gli export "
         "di Arena, MTGO e Moxfield. La sideboard viene ignorata.")
base = st.selectbox("Lista di partenza", NOMI, index=PREDEFINITA, disabled=file is not None)
if file:
    partenza, ignorate = pm.leggi_mazzo(decodifica(file.getvalue()))
    if not partenza:
        st.error("Nel file non ho trovato carte. Scrivi una carta per riga, es. «4 Frogmite».")
        st.stop()
    st.caption(f"Uso il mazzo caricato: {file.name}. Togli il file per tornare alle liste.")
    if ignorate:
        st.warning("Righe ignorate: " + ", ".join(ignorate))
    chiave = f"editor_file_{file.file_id}"
else:
    partenza, chiave = pm.LISTE[base], f"editor_{base}"
sconosciute = [c for c in partenza if c not in CARTE]
if sconosciute:
    st.warning("Carte che il modello non conosce: " + ", ".join(sconosciute) + ". Puoi pescarle, "
               "ma nel consiglio sulla mano e nella simulazione non fanno nulla, "
               "nemmeno se sono terre.")
righe = CARTE + sconosciute

with st.expander("Modifica le carte"):
    tabella = st.data_editor(
        pd.DataFrame({"Carta": righe, "Copie": [partenza.get(c, 0) for c in righe]}),
        column_config={"Copie": st.column_config.NumberColumn(
            min_value=0, max_value=20, step=1, required=True)},
        disabled=["Carta"], hide_index=True, width="stretch", key=chiave,
    )
lista = {c: int(q) for c, q in zip(tabella["Carta"], tabella["Copie"]) if q > 0}
totale = sum(lista.values())
terre = sum(q for c, q in lista.items() if c in pm.TERRE)
st.caption(f"{totale} carte, di cui {terre} terre")
troppe = [c for c, q in lista.items() if q > 4 and c not in BASE]
if troppe:
    st.warning("Più di 4 copie: " + ", ".join(troppe))
if totale != 60:
    st.error("La lista deve avere esattamente 60 carte.")
    st.stop()

scheda_mano, scheda_sim = st.tabs(["Pesca una mano", "Confronta"])


def nuova_mano(mulligan):
    mazzo = [c for c, q in lista.items() for _ in range(q)]
    random.shuffle(mazzo)
    st.session_state.update(mano=mazzo[:7], mazzo=mazzo[7:], pescate=[],
                            mulligan=mulligan, lista_mano=voci(lista))


def pesca_carta():
    if st.session_state.mazzo:
        st.session_state.pescate.append(st.session_state.mazzo.pop(0))


with scheda_mano:
    if st.session_state.get("lista_mano") != voci(lista):
        nuova_mano(0)
    s = st.session_state
    st.button("Nuova mano", type="primary", width="stretch", on_click=nuova_mano, args=(0,))
    a, b = st.columns(2)
    a.button("Mulligan", width="stretch", on_click=nuova_mano, args=(s.mulligan + 1,),
             disabled=s.mulligan >= 6)
    b.button("Pesca una carta", width="stretch", on_click=pesca_carta)

    if s.mulligan:
        st.info(f"Mulligan fatti: {s.mulligan}. Se tieni, metti in fondo {s.mulligan} "
                f"{'carta' if s.mulligan == 1 else 'carte'}.")
    for carta, q in sorted(Counter(s.mano).items(), key=lambda x: (x[0] in pm.MAGIE, x[0])):
        st.write(f"{'🟫' if carta in pm.TERRE else '🔹' if carta in pm.MAGIE else '❔'} {q} × {carta}")
    if pm.tenibile(s.mano):
        st.success("Per il modello: tieni")
    else:
        st.warning("Per il modello: mulligan")
    if s.pescate:
        st.write("**Pescate:** " + ", ".join(s.pescate))

with scheda_sim:
    altre = st.multiselect("Confronta la tua lista con", NOMI, default=["FOTO"])
    n = st.select_slider("Partite per lista", [1000, 2000, 5000, 10000, 20000], value=5000)
    secondo = st.toggle("Gioco per secondo (pesco al turno 1)")
    if st.button("Simula", type="primary", width="stretch"):
        with st.spinner("Sto giocando le partite…"):
            risultati = {"La tua lista": calcola(voci(lista), n, secondo)}
            for nome in altre:
                risultati[nome] = calcola(voci(pm.LISTE[nome]), n, secondo)
        st.dataframe(pd.DataFrame(risultati).round(1), width="stretch")
    st.caption("Avversario fermo, senza bloccanti né rimozioni: i danni servono solo a "
               "confrontare le liste. Con poche partite, differenze di 1-2 punti sono rumore.")
