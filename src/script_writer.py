import re
from typing import Any, Dict

from config import Channel3DConfig
from src.llm_client import LLMClient
from src.spoken_text import scrub_spoken


def generate_3d_script(
    channel: Channel3DConfig,
    topic: Dict[str, Any],
    llm: LLMClient,
) -> Dict[str, Any]:
    """
    Gera roteiro seguindo estritamente as 3 regras do tutorial:
    1) A primeira frase já é o gancho (zero introdução).
    2) Contado em 2ª pessoa ("Imagine que você..." / "Imagine you...").
    3) Cada frase = 1 ideia visual desenhável em 3D (13 a 16 frases curtas = ~45-54s).
    """
    system_prompt = (
        "You are an elite YouTube Shorts scriptwriter for viral 3D stickman-cartoon curiosity stories (style: Ricks Clips). "
        "Every sentence must be vivid, concrete, spoken naturally, and 100% drawable as a 3D scene with characters and physical props. "
        "Return valid JSON only."
    )

    if channel.language == "pt":
        lang_notes = (
            "Write in punchy, natural Brazilian Portuguese with strictly correct spelling. "
            "Use 2nd person ('Imagine que você...', 'você pega...', 'você descobre...'). "
            "For foreign drinks like Danish schnapps/akvavit, write 'aguardente' or 'licor' (NEVER 'sinapse' or 'sinap')."
        )
    else:
        lang_notes = (
            "Write in punchy, conversational American English (like Ricks Clips). "
            "Use 2nd person ('Imagine you...', 'you carry...', 'you realize...')."
        )

    user_prompt = f"""
Topic: {topic.get('title_en')}
Verified facts: {topic.get('core_facts')}
Extra context: {topic.get('web_context', '')[:700]}
Language: {channel.language_name}
{lang_notes}

STRICT SCRIPT RULES:
1) HOOK FIRST: Sentence #1 MUST be an instant bizarre hook or astonishing fact (ZERO "Hey guys", ZERO "Did you know", ZERO preamble).
2) SECOND PERSON: Put the viewer inside the story ("Imagine you..." / "Imagine que você...").
3) EVERY SENTENCE = 1 VISUAL IMAGE: Create 10 to 12 short, punchy sentences (STRICTLY 85 to 110 words TOTAL -> ~38 to 50 seconds spoken, NEVER over 55s!). Each sentence max 10-12 words.
4) VARIED ENVIRONMENTS & OBJECTS (NO LAZY REPETITION): Match each sentence's `environment` literally to where that sentence happens and switch locations across the story — NEVER repeat the same `environment` on more than 2 consecutive sentences! Use:
   - `underground_mine` for caves, limestone mines, tunnels, subterranean depth;
   - `government_hall` for government decisions, laws, officials, presidents;
   - `vault_room` for bank vaults, safes, vault doors opening;
   - `market_square` for markets, prices, crowds, public squares;
   - `mansion_exterior` for mansions, houses, luxury estates;
   - `bank_counter` for payments, trades, contracts, currency exchanges;
   - `ocean_harbor` for islands, seas, navies; `battlefield` for battles; `space_launch` for rockets; `bakery_shop` for bakeries; `factory_floor` ONLY for factories/warehouses; `office_desk` ONLY for modern >=1950 offices/computers!
   NEVER put modern offices/computers in pre-1950 stories. For war/naval/battle stories: include at least one `ocean_harbor` sentence showing the fleet and one `battlefield` sentence. `primary_props` is STAGE DIRECTION metadata picked from the catalog below — NEVER prop codes inside `text`! And whenever a sentence mentions several people (crowd/soldiers/crew/a number of people), `characters_in_scene` MUST include both "hero" and "npc". Include at least 3 concrete numbers/dates/money values across the story!
5) NATURAL SPOKEN TEXT: `text` is what the narrator SAYS ALOUD — write like a storyteller. WRONG: "você viu um Gold_Underline_Bar" / "gold_bar". RIGHT: "uma barra de ouro brilhante". NEVER write prop identifiers, underscores, the word "underline", or English catalog words inside `text` (a PT script speaks PT!). Pick matching `primary_props` as metadata so the viewer literally sees the objects you narrate.

Available 3D environments:
["bank_counter", "vault_room", "street_plaza", "factory_floor", "office_desk", "stage_spotlight", "city_rooftop", "bakery_shop", "ocean_harbor", "palace_throne", "battlefield", "space_launch", "mansion_exterior", "market_square", "underground_mine", "government_hall"]

Available 3D props:
["cheese_wheel", "cheese_pile", "butter_block", "mallet", "vault_door", "coin_stack", "cash_bundle", "wooden_crate", "crate_stack", "earth_layers", "mine_cart", "gold_bar", "briefcase", "bread_loaf", "pastry_cake", "trophy", "cat_3d", "dog_3d", "hourglass", "contract_paper", "newspaper", "stamp_seal", "globe", "crown_pedestal", "soda_can", "submarine", "ship", "warship_fleet", "cannon_3d", "explosion_smoke", "sword_shield", "treasure_chest", "document_scroll", "car_3d", "rocket", "computer_3d", "red_button", "bottle_3d", "flag_3d", "flower_3d", "bulb_3d", "mansion_3d", "chart_up", "chart_down"]

6) ANIMAL & IDENTITY PROTECTION: animals ARE drawable (`cat_3d` = cat/gato, `dog_3d` = dog/cachorro) — if the story's protagonist or any character is an animal, KEEP the animal in `text` and list the animal prop in `primary_props`. NEVER swap a person/animal/species for an object (a cat mayor stays "gato" — NEVER becomes "trophy" or "cake"). v10.20 WORD IMMUTABILITY: NEVER paraphrase, simplify or substitute ANY story word — historical/nature words (manto real, penas, coroa, tucano, cetro) stay letter-exact; EVERY physical object is drawable via `custom_object` with `parts`, so swapping words is FORBIDDEN and pointless. Use EXACT proper names from Verified facts, letter by letter — never misspell, never invent a similar name ("Talkeetna" is NEVER "Talquetna"; if a name is not in the facts, use the generic term: "o santo", "o mercador", "a cidade").
7) STORY OBJECTS ARE SACRED (parametric `custom_object`, now with `parts`): when the sentence's key object/vehicle/animal is NOT in the prop catalog (train, wagon, plane, emu, windmill, machine...), attach a `custom_object` DESCRIBING ITS REAL SHAPE with `parts` primitives (max 8 per object): {{"parts": [{{"shape": "box|cylinder|sphere|cone|torus", "size": [x,y,z], "pos": [x,y,z], "rot": [x,y,z] optional, "color": "#hex", "metal": true|false}}], "label": "short text ON the object (max 12 chars, optional)", "scale": 1.2}}. cylinder size = [raioTopo, raioBase, altura]; sphere size = [raio, escalaY, escalaZ]. Examples: canhão = cylinder escuro inclinado + 2 torus rodas laterais + box base; trem = box vermelho longo + box cabine + cylinder chaminé + 4 cylinder rodas pretas; emu = sphere oval marrom + cylinder pescoço fino + sphere cabeça + cone bico laranja + 2 cylinder pernas; navio = box casco longo escuro + box cabine branca + cylinder mastro; cavalo = sphere corpo alongado marrom #7a5230 + 4 cylinder pernas + cylinder pescoço inclinado + box cabeça + cone cauda; placa de cobre = box vertical achatado #B87333 + box dourado #facc15 gravado no centro; carrinho de mão = box caçamba inclinada + cylinder roda frontal + 2 cylinder cabos traseiros. Named landmarks keep shape "monument|column|statue|urn|tower|arch|plaque" + finish "gold|silver|marble|bronze|neon" + `label` (e.g. HAJI ALI). v10.22 READY-MADE ARCHETYPES (color+scale params, no parts needed): {{"shape": "liquid_wave", "color": "#1E90FF"|#3E1C00|#FF4500}} for floods/tsunamis/beer/lava; {{"shape": "giant_barrel"}} wooden barrels; {{"shape": "collapsible_building"}} buildings that collapse; {{"shape": "quadruped_animal", "color": "#7a5230"}} horses/cattle; {{"shape": "wheeled_carriage"}} carts/wheelbarrows. Use `custom_object` in AT MOST 6 sentences across the ENTIRE script (the story's iconic objects at their key moments) — NEVER in every sentence! NEVER substitute a story object with generic catalog props (wooden_crate, vault_door, cheese_wheel)!
8) DOMAIN VOCABULARY & SEMANTIC COHERENCE: keep the story's real-world domain in `text` — translate by MEANING, never word-by-word into unrelated words. A railway/train story speaks of "a estação de trem", "o vagão", "os trilhos", "a plataforma" (NEVER "mansão", "carro de rua"!). A bakery story speaks of bread/oven. If the domain's iconic object (train, wagon, tram, station clock, ferry) is not in the prop catalog, KEEP the correct word spoken and attach a `custom_object` (shape "monument"/"plaque" with the domain label) to that sentence's key moment. NEVER let a rewrite swap a domain object for an unrelated one, and NEVER cover a domain object with a generic stand-in prop (caixa de papelão, cofre, queijo)!

Return ONLY this JSON:
{{
  "youtube_title": "High-CTR curiosity Short title in {channel.language_name} (max 65 chars, include 1 strong emoji optional)",
  "youtube_description": "2-line engaging summary in {channel.language_name}",
  "protagonist": {{
    "role": "e.g. cheese_maker or citizen or entrepreneur",
    "shirtColor": "#16a34a",
    "accessories": ["beret", "scarf"]
  }},
  "counterpart": {{
    "role": "e.g. banker or official or buyer",
    "shirtColor": "#334155",
    "accessories": ["suit_tie", "glasses"]
  }},
  "sentences": [
    {{
      "id": 1,
      "text": "Spoken sentence #1 (hook)",
      "environment": "vault_room",
      "characters_in_scene": ["hero"],
      "primary_props": ["vault_door", "cheese_pile"],
      "custom_object": {{"shape": "plaque", "finish": "bronze", "label": "1933", "scale": 1.0}},
      "visual_action": "hero pushes open huge vault door revealing glowing cheese pile inside",
      "number_callout": "optional short label like 400.000 or $70K or 1 ANO or empty string",
      "callout_style": "sign_board | calendar_3d | counter_3d",
      "sfx": "none | thud | hammer_tap | pop | vault_open | whoosh | cash_ding"
    }}
  ]
}}
"""
    data = llm.chat_json(system_prompt, user_prompt, temperature=0.6)
    sents = data.get("sentences") or []
    # v10.17: roteiro DEGENERADO (modelo devolveu < 8 frases) -> 1 ciclo de reparo com
    # feedback explícito (run 48119202980 morreu aqui com 2 frases); log do tamanho recebido
    if len(sents) < 8:
        print(f"[script_writer] modelo devolveu {len(sents)} frase(s) — pedindo roteiro completo novamente...")
        repair = llm.chat_json(
            system_prompt,
            user_prompt + (
                f"\n\nATTENTION: your previous answer had ONLY {len(sents)} sentence(s) — that is INVALID. "
                "Return the FULL JSON object with EXACTLY 10 to 12 sentences (85-110 words total), "
                "following ALL the STRICT SCRIPT RULES above."
            ),
            temperature=0.6,
        )
        sents_repair = (repair.get("sentences") or []) if isinstance(repair, dict) else []
        if len(sents_repair) >= 8:
            data = repair
            sents = sents_repair
            print(f"[script_writer] reparo OK: {len(sents)} frases")
    for s in sents:
        if isinstance(s, dict) and s.get("text"):
            s["text"] = re.sub(r"\bsinapse\b|\bsinap\b", "aguardente", s["text"], flags=re.I)
            # v10.11: fonte ÚNICA do texto falado — IDs ("Gold_Underline_Bar") nunca
            # chegam ao TTS; props citados viram frase PT natural deterministicamente
            s["text"] = scrub_spoken(s["text"])
    if len(sents) < 8:
        raise RuntimeError(f"Roteiro curto demais ({len(sents)} frases)")
    return data
