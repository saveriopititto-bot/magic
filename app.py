"""App Streamlit per provare le prime mani. Richiede prime_mani.py nella stessa cartella."""
import random
from collections import Counter

import altair as alt
import pandas as pd
import streamlit as st

import prime_mani as pm

st.set_page_config(page_title="Prime mani Affinity", page_icon="🃏")
st.title("Prime mani – Affinity bianco-blu")

CARTE = list(pm.MAGIE) + list(pm.TERRE)
NOMI = list(pm.LISTE)
PREDEFINITA = next((n for n in NOMI if n.startswith("19 terre")), NOMI[0])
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


stato = st.session_state
stato.setdefault("salvate", {})     # liste modificate dall'utente, solo per questa sessione
stato.setdefault("versione", 0)     # cambia per ripartire da una tabella senza modifiche
stato.setdefault("caricamento", 0)  # cambia per togliere il file caricato
stato.setdefault("base", PREDEFINITA)
liste = {**pm.LISTE, **stato.salvate}


def salva_lista(nuova):
    nome = stato.nome_lista.strip()
    if not nome:
        stato.errore_nome = "Scrivi un nome per la lista."
    elif nome in pm.LISTE or nome == "La tua lista":
        stato.errore_nome = f"«{nome}» è un nome riservato: scegline un altro."
    else:
        stato.salvate[nome] = nuova
        stato.base = nome
        stato.versione += 1
        stato.caricamento += 1
        stato.nome_lista = ""


def annulla_modifiche():
    stato.versione += 1


file = st.file_uploader(
    "Carica un mazzo (.txt)", type="txt", key=f"file_{stato.caricamento}",
    help="Una carta per riga, es. «4 Frogmite». Vanno bene i nomi inglesi e gli export "
         "di Arena, MTGO e Moxfield. La sideboard viene ignorata.")
base = st.selectbox("Lista di partenza", list(liste), key="base", disabled=file is not None)
if file:
    partenza, ignorate = pm.leggi_mazzo(decodifica(file.getvalue()))
    if not partenza:
        st.error("Nel file non ho trovato carte. Scrivi una carta per riga, es. «4 Frogmite».")
        st.stop()
    st.caption(f"Uso il mazzo caricato: {file.name}. Togli il file per tornare alle liste.")
    if ignorate:
        st.warning("Righe ignorate: " + ", ".join(ignorate))
    chiave = f"editor_file_{file.file_id}_{stato.versione}"
else:
    partenza, chiave = liste[base], f"editor_{base}_{stato.versione}"
righe = CARTE + [c for c in partenza if c not in CARTE]

modifica = st.expander("Modifica la lista di partenza")
with modifica:
    st.caption("Cambia le copie (0 = carta tolta) o scrivi una carta nuova nell'ultima riga.")
    tabella = st.data_editor(
        pd.DataFrame({"Carta": righe, "Copie": [partenza.get(c, 0) for c in righe]}),
        column_config={
            "Carta": st.column_config.TextColumn(required=True),
            "Copie": st.column_config.NumberColumn(
                min_value=0, max_value=60, step=1, required=True, default=1)},
        num_rows="dynamic", hide_index=True, width="stretch", key=chiave,
    )
    st.button("Annulla le modifiche", on_click=annulla_modifiche)
lista = Counter()
for carta, q in zip(tabella["Carta"], tabella["Copie"]):
    if pd.notna(carta) and carta.strip() and pd.notna(q) and q > 0:
        lista[pm.NOMI_NOTI.get(carta.strip().casefold(), carta.strip())] += int(q)
lista = dict(lista)
sconosciute = [c for c in lista if c not in CARTE]
if sconosciute:
    st.warning("Carte che il modello non conosce: " + ", ".join(sconosciute) + ". Puoi pescarle, "
               "ma nel consiglio sulla mano e nella simulazione non fanno nulla, "
               "nemmeno se sono terre.")
totale = sum(lista.values())
terre = sum(q for c, q in lista.items() if c in pm.TERRE)
st.caption(f"{totale} carte, di cui {terre} terre")
troppe = [c for c, q in lista.items() if q > 4 and c not in BASE]
if troppe:
    st.warning("Più di 4 copie: " + ", ".join(troppe))
if totale != 60:
    st.error("La lista deve avere esattamente 60 carte.")
    st.stop()

with modifica:
    st.text_input("Nome della lista modificata", key="nome_lista")
    a, b = st.columns(2)
    a.button("Salva tra le liste", width="stretch", on_click=salva_lista, args=(lista,))
    b.download_button("Scarica .txt", "\n".join(f"{q} {c}" for c, q in lista.items()) + "\n",
                      file_name="mazzo.txt", mime="text/plain", width="stretch")
    if errore := stato.pop("errore_nome", None):
        st.error(errore)
    st.caption("Le liste salvate restano finché non chiudi o ricarichi la pagina. "
               "Per conservarle, scarica il .txt e ricaricalo quando ti serve.")

scheda_mano, scheda_graf, scheda_sim = st.tabs(["Pesca una mano", "Grafici", "Confronta"])

# tipo: (colore su sfondo chiaro, colore su sfondo scuro)
TIPI = {
    "Terre": ("#257de0", "#338ced"),
    "Creature": ("#f47230", "#e76624"),
    "Altri artefatti": ("#00b894", "#00a888"),
    "Altre magie": ("#f2a600", "#d28e05"),
    "Non conosciute": ("#8a8a8a", "#8a8a8a"),
}


def tipo(carta):
    if carta in pm.TERRE:
        return "Terre"
    if carta not in pm.MAGIE:
        return "Non conosciute"
    _, _, _, artefatto, forza = pm.MAGIE[carta]
    return "Creature" if forza is not None else "Altri artefatti" if artefatto else "Altre magie"


def grafico_curva(lista, scuro):
    costi = Counter()
    for c, q in lista.items():
        if c in pm.MAGIE:
            costi[pm.MAGIE[c][0] + len(pm.MAGIE[c][1])] += q
    dati = pd.DataFrame([{"Costo": k, "Carte": costi[k]}
                         for k in range(max(costi, default=0) + 1)])
    base = alt.Chart(dati).encode(
        x=alt.X("Costo:O", title="Costo di mana", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Carte:Q", title=None, axis=None),
        tooltip=["Costo", "Carte"])
    barre = base.mark_bar(size=24, cornerRadiusEnd=4, color=TIPI["Terre"][scuro])
    numeri = base.mark_text(dy=-9, fontSize=13, color="#efefef" if scuro else "#191919").encode(
        text="Carte:Q")
    return (barre + numeri).properties(height=260)


def grafico_torta(lista, scuro):
    conta = Counter()
    for c, q in lista.items():
        conta[tipo(c)] += q
    presenti = [t for t in TIPI if conta[t]]
    dati = pd.DataFrame([{"Tipo": t, "Carte": conta[t], "ordine": i,
                          "Quota": conta[t] / sum(conta.values())}
                         for i, t in enumerate(presenti)])
    base = alt.Chart(dati).encode(
        theta=alt.Theta("Carte:Q", stack=True), order="ordine:Q",
        tooltip=["Tipo", "Carte", alt.Tooltip("Quota:Q", format=".0%")])
    fette = base.mark_arc(outerRadius=95, padAngle=0.02).encode(
        color=alt.Color("Tipo:N", title=None, sort=presenti,
                        scale=alt.Scale(domain=presenti,
                                        range=[TIPI[t][scuro] for t in presenti]),
                        legend=alt.Legend(orient="bottom", columns=2)))
    numeri = base.mark_text(radius=112, fontSize=13,
                            color="#efefef" if scuro else "#191919").encode(text="Carte:Q")
    return (fette + numeri).properties(height=360)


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

with scheda_graf:
    scuro = st.context.theme.type == "dark"
    st.subheader("Curva di mana")
    if any(c in pm.MAGIE for c in lista):
        st.altair_chart(grafico_curva(lista, scuro), width="stretch")
    st.caption("Numero di carte per costo stampato, terre escluse. Con affinità e improvvisare "
               "alcune carte costano meno in partita."
               + (" Le carte che il modello non conosce non sono contate." if sconosciute else ""))
    st.subheader("Composizione del mazzo")
    st.altair_chart(grafico_torta(lista, scuro), width="stretch")

with scheda_sim:
    altre = st.multiselect("Confronta la tua lista con", list(liste), default=["FOTO"], key="altre")
    n = st.select_slider("Partite per lista", [1000, 2000, 5000, 10000, 20000], value=5000)
    secondo = st.toggle("Gioco per secondo (pesco al turno 1)")
    if st.button("Simula", type="primary", width="stretch"):
        with st.spinner("Sto giocando le partite…"):
            risultati = {"La tua lista": calcola(voci(lista), n, secondo)}
            for nome in altre:
                risultati[nome] = calcola(voci(liste[nome]), n, secondo)
        st.dataframe(pd.DataFrame(risultati).round(1), width="stretch")
    st.caption("Avversario fermo, senza bloccanti né rimozioni: i danni servono solo a "
               "confrontare le liste. Con poche partite, differenze di 1-2 punti sono rumore.")
