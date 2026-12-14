#!/usr/bin/env python3
"""Fase 2 (v10.24) — monetary_context: classificação monetária POR OCORRÊNCIA.

Fonte ÚNICA de verdade para a pergunta "este número é dinheiro?".

Uso (arquitetura v3 aprovada):
    storyboard_director.py (decisão de CENA, shot-level):
        R1 — _inject_literal_visuals: injeta cash_bundle se has_monetary(texto do beat)
        R2 — finalizador: retém cash_bundle/coin_stack/gold_bar se _MONEY_RE literal
             OU has_monetary(narrationText)
        R3 — estilo do callout: counter_3d se existe ocorrência numérica COM MAGNITUDE
             (display numérico — independe de ser dinheiro)
    quality_gate_3d.py (decisão POR PALAVRA FALADA):
        R4 — tokens de magnitude NÃO são mais hints monetários diretos; exige props de
             dinheiro somente se a ocorrência INDIVIDUAL alinhada for "monetary"
             (spoken_window_occurrence: alinhamento exato monotônico da janela de
             wordTimings ao narrationText em runs verbatim-contíguos de CARDINALIDADE
             MÁXIMA + unicidade + run verbatim mínimo de 3 tokens — a associação só
             vale se a posição escrita for a MESMA em todos os alinhamentos máximos E
             a palavra tiver contexto verbatim suficiente; extras/ambíguos/
             contaminantes isolados ou em bigrama => None).
             AJUSTE 1: has_monetary NUNCA é usado no gate; associação não
             demonstrável => None => não exigir (nunca herdar a classificação de
             outra ocorrência — falso positivos do ordinal e do "primeiro bloco"
             corrigidos nas rodadas P3-2/P3-3).

Hierarquia de evidências (precedência dentro de CADA ocorrência):
    E1  moeda explícita vinculada (símbolo no prefixo adjacente ou palavra-moeda no
        sufixo)                                                     -> monetary
    E2  unidade não-financeira vinculada no sufixo                  -> quantity
        (E2 vence E3/E4: "movimentou 5 milhões de pessoas" = quantity)
    E3  termo financeiro forte na MESMA cláusula, <=5 tokens antes  -> monetary
    E4  verbo financeiro ambíguo isolado ("movimentou")             -> unknown
    E5  contexto fraco (empresa/valor/projeto/cidade + chegou a/
        atingiu/ultrapassou/possui/registrou)                       -> unknown
    E6  número sem qualquer evidência                               -> unknown
    "unknown" NUNCA exige props monetárias em nenhuma camada (comportamento
    conservador aprovado).

Limites de cláusula (AJUSTE 2): nenhuma evidência cruza [.!?:;…] nem quebra de
linha; vírgulas não encerram a cláusula, mas contam na janela de proximidade.

Magnitudes/abreviações (AJUSTE 3): mil, milhão/milhões (com/sem acento),
bilhão/bilhões, million(s)/billion(s), mi, bi, M, B — M/B somente MAIÚSCULOS
aderentes ao número; "5 m" NÃO é magnitude. Abreviação de magnitude nunca é
evidência monetária por si só ("300M" nu = unknown).

Somente biblioteca padrão; não importa módulos do pipeline (sem dependência
circular); classificação independente das regras de geração visual.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional

__all__ = [
    "MonetaryOccurrence",
    "find_monetary_occurrences",
    "has_monetary",
    "spoken_token_occurrence",
    "spoken_window_occurrence",
    "MAGNITUDE_TOKENS",
]

VALID_CLASSIFICATIONS = ("monetary", "quantity", "unknown")


@dataclass(frozen=True)
class MonetaryOccurrence:
    """Uma ocorrência numérica individual e sua classificação contextual."""
    raw: str                # span bruto no texto, ex. "3 bilhões", "300M", "50 mil"
    start: int              # offset do início do número
    end: int                # offset do fim da magnitude (exclusivo)
    number: str             # "1,2" | "300" | "1.200.000" | "50"
    magnitude: str          # "mil" | "milhões" | "bi" | "M" | ... ; "" se nula
    classification: str     # "monetary" | "quantity" | "unknown"
    evidence: str           # código da evidência que decidiu (E1..E6)
    detail: str             # termo concreto que decidiu, ex. "R$", "habitantes"


# ── normalização (lower + strip pontuação + REMOÇÃO REAL de diacríticos) ──
# NFD é obrigatório: unicodedata.combining() não marca caracteres precompostos
# (õ, á, ç...), então o norm do quality gate preserva acento; aqui os léxicos são
# sem acento, então decompomos antes de descartar as marcas.
_PUNCT_STRIP = ".,;:!?\u2026\"'()[]"


def _norm_token(w: str) -> str:
    s = str(w).lower().strip()
    s = s.strip(_PUNCT_STRIP)
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return unicodedata.normalize("NFC", s)


def _in_lex(norm: str, lex: frozenset) -> bool:
    """Casa o token normalizado contra o léxico, aceitando plural regular (-s)."""
    if norm in lex:
        return True
    return norm.endswith("s") and norm[:-1] in lex


# ── tokenizador de janelas (palavras + símbolos de moeda, com offsets) ──
# Números decimais/milhar ("1,5", "1.200.000") são UM token — mesma granularidade dos
# produtores de wordTimings (EdgeTTS WordBoundary e Whisper emitem "1,5" como uma
# palavra; P3, rodada de auditoria). R$/US$ antes de $ e do bloco numérico.
_TOKEN_RE = re.compile(r"R\$|US\$|\$|€|£|¥|\d+(?:[.,]\d+)*|[^\W_]+")

# ── separadores de cláusula (AJUSTE 2): evidência nunca atravessa ──
# (definidos em _SEP_CHARS / _is_separator abaixo; "." entre dígitos é milhar)

# ── léxicos (forma normalizada, sem acento) ──────────────────────────────────
_CURRENCY_SYMBOLS = frozenset({"r$", "us$", "$", "€", "£", "¥"})
_CURRENCY_WORDS = frozenset({
    "reais", "dolar", "dolares", "dollar", "dollars", "euro", "euros",
    "libra", "libras", "franco", "francos", "peso", "pesos", "iene", "ienes",
})
_UNITS = frozenset({
    "habitante", "pessoa", "visualizacao", "visualizacoes", "usuario",
    "tonelada", "metro", "km", "quilometro", "milha", "ano", "dia", "hora",
    "celula", "especie", "arvore", "carro", "casa", "animal",
    "funcionario", "estudante", "soldado", "turista", "seguidor",
    "download", "copia", "vida", "quilo", "view",
})
_STRONG_FINANCE = frozenset({
    "faturamento", "receita", "prejuizo", "investimento", "verba",
    "orcamento", "multa", "salario", "divida", "custo", "arrecadacao",
    "fortuna", "riqueza",
    "faturou", "custou", "investiu", "arrecadou", "pagou", "comprou",
    "vendeu", "gastou",
})
_AMBIGUOUS_VERBS = frozenset({"movimentou"})
_WEAK_SUBJECTS = frozenset({"empresa", "valor", "projeto", "cidade"})
_WEAK_VERBS = frozenset({
    "chegou", "atingiu", "alcancou", "ultrapassou", "registrou", "possui",
})

# ── lexer de ocorrências ─────────────────────────────────────────────────────
# CONVENÇÃO NUMÉRICA (rodada 6/P1 — documentada): o padrão de número espelha
# EXATAMENTE a tokenização do pipeline (_TOKEN_RE: \d+(?:[.,]\d+)*). A leitura de
# VALOR é irrelevante para E1–E6 — a classificação depende só de evidência
# contextual (símbolo, palavra-moeda, unidade, termo financeiro), nunca do número
# em si — então NÃO se decide aqui o que é decimal vs. separador de milhar.
# Formas aceitas como UM único número: decimais "1.5" e "1,5"; milhares
# "1.200.000" e "1,200,000"; mistos "1.200,50". Separador seguido de não-dígito
# encerra o número (ponto/vírgula de fim de frase nunca são absorvidos:
# "Em 2024. Depois..." mantém "2024" isolado). GARANTIA ESTRUTURAL: cada número
# que o tokenizador enxerga como um único token gera no MÁXIMO uma ocorrência,
# com span contido nesse token (antes deste fix, "1.5 million dollars" gerava
# "1" + "5 million" e "1,200,000 dollars" gerava "1,200" + "000").
# Abreviações (rodada 6/P2): M/B somente MAIÚSCULOS e ANEXADAS ao número —
# "300M"/"300B" têm magnitude; "300 M"/"300 B" NÃO têm (o \s? antigo permitia
# espaço e contradizia o contrato aprovado). mi/bi MINÚSCULOS com ou sem espaço
# ("5 mi", "5bi"); "m"/"b" minúsculos nunca são magnitude; extensos inalterados.
# Magnitudes-palavra case-insensitive (?i:...) cobrem maiúsculas/sem acento;
# abreviações são case-sensitivas por aprovação, com fronteira de palavra
# (?![A-Za-z0-9]) — "5 m" (metro) nunca casa (AJUSTE 3). "milhares" nunca casa:
# "mil" é bloqueado por \b dentro de "milhares" e "milhares" não está na lista de
# magnitudes (verificação final R3).
_OCC_RE = re.compile(
    r"(?P<num>\d+(?:[.,]\d+)*)"
    r"(?:"
    r"\s?(?P<mag>(?i:milhões|milhão|milhoes|milhao|bilhões|bilhão|bilhoes|bilhao|millions?|billions?|mil))\b"
    r"|\s?(?P<abbr2>mi|bi)(?![A-Za-z0-9])"
    r"|(?P<abbr>[MB])(?![A-Za-z0-9])"
    r")?"
)


# "." entre dígitos (separador de milhar/decimal) NÃO é fronteira de cláusula.
_SEP_CHARS = ".!?:;\u2026\n\r"


def _is_separator(text: str, i: int) -> bool:
    if text[i] not in _SEP_CHARS:
        return False
    if text[i] == "." and 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit():
        return False  # ponto de milhar/decimal dentro de um número
    return True


def _clause_bounds(text: str, pos: int) -> tuple:
    """Cláusula [start, end) que contém `pos` (AJUSTE 2: limites duros)."""
    prev_end = 0
    i = 0
    n = len(text)
    while i < n:
        if _is_separator(text, i):
            j = i + 1
            while j < n and _is_separator(text, j):
                j += 1
            if j <= pos:
                prev_end = j
                i = j
                continue
            return (prev_end, i)
        i += 1
    return (prev_end, n)


def _token_index_at(tokens, pos: int) -> Optional[int]:
    for i, (_, s, e) in enumerate(tokens):
        if s <= pos < e:
            return i
    return None


def _classify(text: str, occ_start: int, occ_end: int) -> tuple:
    """Aplica E1→E6 à ocorrência [occ_start, occ_end) usando SOMENTES a cláusula dela."""
    cs, ce = _clause_bounds(text, occ_start)
    tokens = [
        (mm.group(0), cs + mm.start(), cs + mm.end())
        for mm in _TOKEN_RE.finditer(text[cs:ce])
    ]
    j = _token_index_at(tokens, occ_start)          # token do número
    jmag = _token_index_at(tokens, occ_end - 1)     # token da magnitude (ou do número)
    if j is None or jmag is None:
        return ("unknown", "E6", "sem evidência")

    suffix = range(jmag + 1, min(jmag + 4, len(tokens)))   # <=3 tokens após a magnitude

    # ── E1(a): símbolo de moeda adjacente no prefixo (R$ 3 bilhões / US$300M) ──
    if j > 0 and _norm_token(tokens[j - 1][0]) in _CURRENCY_SYMBOLS:
        return ("monetary", "E1", _norm_token(tokens[j - 1][0]))
    # ── E1(b): palavra-moeda no sufixo ("50 mil reais", "3 bilhões de dólares") ──
    for k in suffix:
        t = _norm_token(tokens[k][0])
        if t == "de":
            continue
        if _in_lex(t, _CURRENCY_WORDS):
            return ("monetary", "E1", t)
    # ── E2: unidade não-financeira vinculada (vence E3/E4 por precedência) ──
    for k in suffix:
        t = _norm_token(tokens[k][0])
        if t == "de":
            continue
        if t in _UNITS or (t.endswith("s") and t[:-1] in _UNITS):
            return ("quantity", "E2", t)
    # ── E3: termo financeiro forte, mesma cláusula, <=5 tokens antes ──
    for k in range(j - 1, max(-1, j - 6), -1):
        t = _norm_token(tokens[k][0])
        if _in_lex(t, _STRONG_FINANCE):
            return ("monetary", "E3", t)
    # ── E4: verbo ambíguo isolado NÃO decide dinheiro ──
    if j > 0:
        t = _norm_token(tokens[j - 1][0])
        if t in _AMBIGUOUS_VERBS:
            return ("unknown", "E4", t)
    # ── E5: contexto fraco NÃO decide dinheiro ──
    for k in range(j - 1, max(-1, j - 6), -1):
        t = _norm_token(tokens[k][0])
        if _in_lex(t, _WEAK_SUBJECTS):
            return ("unknown", "E5", t)
        if _in_lex(t, _WEAK_VERBS):
            return ("unknown", "E5", t)
    # ── E6: número sem evidência ──
    return ("unknown", "E6", "sem evidência")


def find_monetary_occurrences(text: str) -> List[MonetaryOccurrence]:
    """Identifica CADA ocorrência numérica individualmente e classifica em contexto.

    Não decide o texto inteiro de uma vez: cada número recebe classificação e
    evidência próprias ("5 milhões de habitantes e R$ 3 bilhões" =>
    [quantity/E2/habitantes, monetary/E1/R$])."""
    text = str(text or "")
    if not text:
        return []
    out: List[MonetaryOccurrence] = []
    for m in _OCC_RE.finditer(text):
        mag = m.group("mag") or m.group("abbr") or m.group("abbr2") or ""
        start = m.start("num")
        end = m.end()
        cls, ev, det = _classify(text, start, end)
        out.append(MonetaryOccurrence(
            raw=text[start:end].strip(),
            start=start,
            end=end,
            number=m.group("num"),
            magnitude=mag,
            classification=cls,
            evidence=ev,
            detail=det,
        ))
    return out


def has_monetary(text: str) -> bool:
    """True somente se ≥1 ocorrência classificada "monetary".

    USO EXCLUSIVO na camada storyboard (decisão de CENA: R1/R2). NÃO substitui a
    classificação individual no quality gate (AJUSTE 1)."""
    return any(o.classification == "monetary" for o in find_monetary_occurrences(text))


def spoken_token_occurrence(
    text: str,
    expected_token: str,
    ordinal: int = 0,
) -> Optional[MonetaryOccurrence]:
    """Ocorrência INDIVIDUAL pela k-ésima instância ESCRITA do token (uso DIRETO).

    Semântica direta: `ordinal` é a posição do token NO PRÓPRIO narrationText (0 =
    primeira instância escrita). Use somente quando o ordinal é conhecido no próprio
    texto (ex.: sequência falada == texto sem contaminação, testes unitários). Para
    alinhar a JANELA de wordTimings do shot — que pode conter palavras extras do shot
    vizinho — use `spoken_window_occurrence()`: alinhamento de sequência completa +
    guarda de provabilidade, imune ao deslocamento de ordinal entre palavras
    repetidas (falso positivo corrigido na rodada P3-2 da auditoria).

    Requisitos (AJUSTE 1, mantidos):
      - correspondência EXATA: o token apontado deve ser a MAGNITUDE de uma
        ocorrência (igualdade de span e de texto normalizado);
      - qualquer divergência / ordinal fora do alcance => None;
      - NUNCA fallback aproximado; NUNCA presume que uma ocorrência próxima é a
        correta; incerteza => None => o gate NÃO exige (regra fundamental mantida)."""
    toks = list(_TOKEN_RE.finditer(str(text or "")))
    exp_norm = _norm_token(expected_token)
    if not exp_norm:
        return None
    if not isinstance(ordinal, int) or isinstance(ordinal, bool) or ordinal < 0:
        return None
    idxs = [m for m in toks if _norm_token(m.group(0)) == exp_norm]
    if ordinal >= len(idxs):
        return None
    mtok = idxs[ordinal]
    for occ in find_monetary_occurrences(text):
        if not occ.magnitude:
            continue
        if _norm_token(occ.magnitude) != exp_norm:
            continue
        if occ.start <= mtok.start() and mtok.end() <= occ.end:
            return occ
    return None


# ── P3-3: alinhamento por RUNS verbatim + UNICIDADE entre alinhamentos máximos ──
_NEG = -(1 << 60)


def _window_pair_positions(
    spoken_norms: List[str], written_norms: List[str], i: int
) -> List[int]:
    """Posições escritas `j` que a palavra falada `i` ocupa em ALGUM alinhamento
    válido de CARDINALIDADE MÁXIMA.

    Alinhamento válido = correspondência monotônica por IGUALDADE EXATA
    normalizada, onde tokens CONSECUTIVOS da janela que casam precisam ocupar
    posições CONSECUTIVAS do texto (runs verbatim-contíguos); lacunas no texto só
    são permitidas onde a janela tem palavra extra sem correspondência (palavra de
    shot vizinho / pontuação divergente). Isso impede o "spanning" semântico
    (ex.: casar "milhões de" da 1ª ocorrência com "habitantes" da 2ª pulando a
    frase inteira).

    Retorno: 0 posições = palavra extra (não participa de nenhum alinhamento
    máximo); 1 posição = associação demonstravelmente única (igual em TODOS os
    alinhamentos máximos); >1 = existem explicações máximas distintas e igualmente
    válidas => ambíguo. A unicidade é PROVADA pela decomposição de prefixo/sufixo
    da DP (par (i→j) pertence a algum alinhamento máximo sse
    antes(i,j) + 1 + depois(i,j) == total)."""
    n, m = len(spoken_norms), len(written_norms)
    # ── forward: FU/FM sobre prefixos ──
    # FU[a][b]: spoken[0..a) alinhado usando written[<b), spoken a-1 SEM par.
    # FM[a][b]: spoken[0..a) alinhado usando written[<b), spoken a-1 CASADO em b-1.
    FU = [[0] * (m + 1) for _ in range(n + 1)]
    FM = [[_NEG] * (m + 1) for _ in range(n + 1)]
    PFU = [[0] * (m + 1) for _ in range(n + 1)]  # pref-max de FU[a][·]
    for a in range(1, n + 1):
        sa = spoken_norms[a - 1]
        prevU, prevM, rowU, rowM, pref = FU[a - 1], FM[a - 1], FU[a], FM[a], PFU[a]
        run = 0
        for b in range(m + 1):
            run = run if run >= prevU[b] else prevU[b]
            pref[b] = run
            best = prevU[b] if prevU[b] >= prevM[b] else prevM[b]
            if run > best:
                best = run
            if b > 0 and rowU[b - 1] > best:
                best = rowU[b - 1]
            rowU[b] = best
            if b > 0 and sa == written_norms[b - 1]:
                v = prevM[b - 1] if prevM[b - 1] >= pref[b - 1] else pref[b - 1]
                if v > _NEG:
                    rowM[b] = v + 1
    # ── backward: BU/BM sobre sufixos ──
    # BU[i][j]: spoken[i..) alinhado usando written[≥j], spoken i SEM par.
    # BM[i][j]: spoken[i..) alinhado usando written[≥j], spoken i CASADO em j.
    BU = [[0] * (m + 1) for _ in range(n + 1)]
    BM = [[_NEG] * (m + 1) for _ in range(n + 1)]
    PBU = [[0] * (m + 1) for _ in range(n + 1)]  # suf-max de BU[i][·]
    for a in range(n - 1, -1, -1):
        sa = spoken_norms[a]
        nxtU, nxtM, rowU, rowM, pref = BU[a + 1], BM[a + 1], BU[a], BM[a], PBU[a]
        run = 0
        for b in range(m, -1, -1):
            run = run if run >= nxtU[b] else nxtU[b]
            pref[b] = run
            best = nxtU[b] if nxtU[b] >= nxtM[b] else nxtM[b]
            if run > best:
                best = run
            if b < m and rowU[b + 1] > best:
                best = rowU[b + 1]
            rowU[b] = best
            if b < m and sa == written_norms[b]:
                v = nxtM[b + 1] if nxtM[b + 1] >= pref[b + 1] else pref[b + 1]
                if v > _NEG:
                    rowM[b] = v + 1
    # pref-max de FU[a][·] por linha (estado "palavra a-1 SEM par" na condição do par)
    PFUF = [[0] * (m + 1) for _ in range(n + 1)]
    for a in range(n + 1):
        run = 0
        for b in range(m + 1):
            run = run if run >= FU[a][b] else FU[a][b]
            PFUF[a][b] = run
    total = FU[n][m]
    for b in range(m + 1):
        if FM[n][b] > total:
            total = FM[n][b]  # alinhamentos cujo ÚLTIMO token falado está casado
    js: List[int] = []
    ti = spoken_norms[i]
    for j in range(m):
        if written_norms[j] != ti:
            continue
        before = PFUF[i][j]
        if i > 0 and j > 0 and FM[i][j] > before:
            before = FM[i][j]
        if before <= _NEG:
            continue
        after = BU[i + 1][j + 1] if j + 1 <= m else 0
        if i + 1 <= n and j + 1 < m and BM[i + 1][j + 1] > after:
            after = BM[i + 1][j + 1]
        if before + 1 + after == total:
            js.append(j)
    return js


# T17a/T17b (rodada 5): comprimento MÍNIMO do run verbatim-contíguo que contém o
# par (palavra falada → posição escrita) para a associação ser aceita. Uma palavra
# ISOLADA (run=1) ou palavra+1 vizinho (run=2 — ex. o bigrama formulaico "milhões
# de") não prova correspondência: um contaminante do shot vizinho que ocorre uma
# única vez no narrationText (ou cujo bigrama ocorre uma única vez) associaria
# "inequivocamente" — a unicidade da posição escrita não é prova de proveniência
# (tokens não carregam informação de origem). 3 tokens = o contexto discriminante
# do precedente T16c (['milhões','de','reais'] etc.). LIMITAÇÃO documentada: um
# fragmento contaminante de >= 3 tokens que case com trecho ÚNICO do texto segue
# indistinguível de uma janela T16c legítima usando apenas tokens+texto (ver
# T17b-3); em produção a janela real contém a fala do próprio shot (âncora) e o
# alinhamento de cardinalidade máxima rejeita o vazamento por monotonia/ajuste.
_MIN_ASSOC_RUN = 3


def spoken_window_occurrence(
    text: str,
    window_tokens: List[str],
    word_index: int,
) -> Optional[MonetaryOccurrence]:
    """Ocorrência INDIVIDUAL da palavra falada na posição `word_index` da JANELA do
    shot (P3-3: associação demonstravelmente INEQUÍVACA).

    Mecanismo (substitui o SequenceMatcher da rodada P3-2 — ele escolhia o primeiro
    bloco exato e a guarda `bloco>=2` aceitava janelas parciais ambíguas, ex.
    ["milhões","de"], que casam tanto com a ocorrência monetary quanto com a
    quantity; ver T16a):
      1. a janela falada é alinhada ao narrationText por correspondência monotônica
         EXATA em runs verbatim-contíguos (tokens consecutivos casados ocupam
         posições consecutivas do texto; extras do shot vizinho ficam sem par e
         permitem as únicas lacunas);
      2. para a palavra-alvo coletam-se as posições escritas que ela ocupa em TODOS
         os alinhamentos de CARDINALIDADE MÁXIMA (decomposição prefixo/sufixo da
         DP) — não basta "o melhor alinhamento": é preciso provar que a associação
         não poderia ser outra igualmente válida;
      3. exatamente 1 posição E run verbatim da palavra >= _MIN_ASSOC_RUN (3 tokens
         contíguos) => associação aceita; 0 posições => palavra extra do shot
         vizinho; >1 posições => ambíguo (contextos repetidos/indistinguíveis ou
         janela parcial sem contexto suficiente) => None; run < 3 (palavra isolada
         ou bigrama) => None MESMO com posição única — T17a/T17b: a existência de
         uma ocorrência escrita única NÃO prova que a palavra falada veio desta
         narração (um contaminante do shot vizinho associaria igualmente);
      4. o token escrito alvo deve estar dentro do span da magnitude de uma
         ocorrência, retornada com a SUA classificação individual — quantity nunca
         herda monetary; unknown nunca herda monetary;
      5. NUNCA fallback aproximado: sem similaridade, sem "próximo mais provável";
         na dúvida, None (o gate NÃO exige)."""
    text = str(text or "")
    toks = [str(t) for t in (window_tokens or [])]
    if not isinstance(word_index, int) or isinstance(word_index, bool):
        return None
    if word_index < 0 or word_index >= len(toks):
        return None
    exp_norm = _norm_token(toks[word_index])
    if not exp_norm:
        return None
    matches = list(_TOKEN_RE.finditer(text))
    spans = [(m.start(), m.end()) for m in matches]
    written_norms = [_norm_token(m.group(0)) for m in matches]
    spoken_norms = [_norm_token(t) for t in toks]
    if not written_norms:
        return None
    target_js = _window_pair_positions(spoken_norms, written_norms, word_index)
    if len(target_js) != 1:
        return None  # extra (0) ou ambíguo (>1): associação não demonstrável
    # T17a/T17b (rodada 5): prova de unicidade não basta — exige run verbatim
    # mínimo (a palavra precisa de >= _MIN_ASSOC_RUN-1 vizinhos alinhados
    # contíguos). Palavra isolada ou bigrama => evidência insuficiente => None.
    j = target_js[0]
    left = 0
    while (word_index - left - 1 >= 0 and j - left - 1 >= 0
           and spoken_norms[word_index - left - 1] == written_norms[j - left - 1]):
        left += 1
    right = 0
    while (word_index + right + 1 < len(spoken_norms)
           and j + right + 1 < len(written_norms)
           and spoken_norms[word_index + right + 1] == written_norms[j + right + 1]):
        right += 1
    if 1 + left + right < _MIN_ASSOC_RUN:
        return None  # run < 3: contaminante único/bigramo associa igual => conservador
    ws, we = spans[j]
    for occ in find_monetary_occurrences(text):
        if not occ.magnitude:
            continue
        if _norm_token(occ.magnitude) != exp_norm:
            continue
        if occ.start <= ws and we <= occ.end:
            return occ
    return None


# Tokens de magnitude (que o quality gate reconhece como "palavra falada de
# magnitude" — o gate NÃO os trata como dinheiro direto: cada um é resolvido por
# spoken_window_occurrence() com a janela falada do shot e a ocorrência individual
# no narrationText). Formas com E SEM acento:
# o norm do gate NÃO decompõe NFD, então "milhões" chega aqui com til; o norm
# deste módulo decompõe, e as comparações internas (magnitude×token) funcionam
# com qualquer das duas formas.
MAGNITUDE_TOKENS = frozenset({
    "mil", "milhao", "milhão", "milhoes", "milhões",
    "bilhao", "bilhão", "bilhoes", "bilhões",
    "million", "millions", "billion", "billions",
    "mi", "bi", "m", "b",
})
