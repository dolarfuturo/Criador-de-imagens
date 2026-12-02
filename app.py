import io
import os
import re
import zipfile
import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Criador de Imagens por Cenas", page_icon="🎨", layout="centered")

st.title("🎨 Criador de Imagens por Cenas")
st.caption("Estilo e formato travados: digite apenas o que acontece em cada cena e baixe numerado.")

ESTILO_PADRAO_HQ = (
    "Comic book illustration style, bold black ink outlines, vibrant colors, "
    "classic motorsport graphic novel aesthetic, dramatic lighting, full bleed artwork, "
    "no borders, no text, no captions, no watermarks."
)

with st.sidebar:
    st.header("⚙️ Padrão Visual")
    api_key = st.text_input(
        "Gemini API Key",
        value=os.getenv("GEMINI_API_KEY", ""),
        type="password",
        help="Ou defina a variável de ambiente GEMINI_API_KEY.",
    )
    formato = st.radio(
        "Formato da imagem",
        ["Vertical 9:16 (Reels / Facebook)", "Horizontal 16:9 (YouTube / Feed)"],
        index=0,
    )
    modelo_imagem = st.selectbox(
        "Modelo de imagem",
        ["imagen-3.0-generate-002", "gemini-2.5-flash-image"],
        index=0,
    )
    estilo_fixo = st.text_area(
        "Estilo base fixo (não precisa mexer sempre)",
        value=ESTILO_PADRAO_HQ,
        height=110,
    )

aspect_ratio = "9:16" if "9:16" in formato else "16:9"


def extrair_cenas_visuais(texto: str):
    """Aceita 'Cena 1: descrição...' ou uma descrição visual por linha."""
    linhas = [ln.strip() for ln in texto.strip().splitlines() if ln.strip()]
    cenas = []
    padrao_cena = re.compile(r"(?i)^cena\s*(\d+)(?:\s*\[[^\]]+\])?\s*:\s*(.+)$")

    for idx_fallback, ln in enumerate(linhas, start=1):
        m = padrao_cena.match(ln)
        if m:
            num = int(m.group(1))
            desc = m.group(2).strip()
        else:
            num = idx_fallback
            desc = ln
        if desc:
            cenas.append((num, desc))
    return cenas


def gerar_bytes_imagem(client: genai.Client, modelo: str, prompt_completo: str, aspect: str) -> bytes:
    if modelo.startswith("imagen"):
        res = client.models.generate_images(
            model=modelo,
            prompt=prompt_completo,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio=aspect,
                output_mime_type="image/png",
            ),
        )
        if not res.generated_images:
            raise RuntimeError("Nenhuma imagem retornada pelo modelo.")
        return res.generated_images[0].image.image_bytes
    else:
        res = client.models.generate_content(
            model=modelo,
            contents=prompt_completo,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio=aspect),
            ),
        )
        for cand in getattr(res, "candidates", []) or []:
            content = getattr(cand, "content", None)
            for part in getattr(content, "parts", []) or []:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    return inline.data
        raise RuntimeError("Nenhuma imagem encontrada na resposta do modelo.")


st.subheader("1️⃣ Descreva as cenas")
exemplo_cenas = (
    "Cena 1: Silver and blue Formula 1 cars racing side by side through a sweeping corner with grandstands and flags\n"
    "Cena 2: Red Formula 1 car speeding down the main straight with tire sparks and dramatic stadium lights\n"
    "Cena 3: Close view of a race car cockpit and helmet entering a tight chicane"
)

texto_cenas = st.text_area(
    "Uma cena por linha (pode usar 'Cena 1: ...' ou escrever direto)",
    value=exemplo_cenas,
    height=170,
)

cenas_lista = extrair_cenas_visuais(texto_cenas)
if cenas_lista:
    st.caption(f"Cenas prontas para gerar: {len(cenas_lista)} | Formato: {aspect_ratio}")

if st.button("🎨 Gerar Imagens das Cenas", type="primary", use_container_width=True):
    chave_ativa = api_key.strip() or os.getenv("GEMINI_API_KEY", "").strip()
    if not chave_ativa:
        st.error("Informe sua `GEMINI_API_KEY` na barra lateral ou nas variáveis de ambiente.")
        st.stop()

    if not cenas_lista:
        st.error("Digite pelo menos uma cena para gerar.")
        st.stop()

    client = genai.Client(api_key=chave_ativa)
    resultados = {}
    barra = st.progress(0, text="Gerando imagens...")
    status = st.empty()

    total = len(cenas_lista)
    for idx, (num_cena, desc_cena) in enumerate(cenas_lista, start=1):
        status.info(f"Gerando imagem da Cena {num_cena} ({idx}/{total})...")
        prompt_final = f"{estilo_fixo.strip()} Scene details: {desc_cena}."
        try:
            img_bytes = gerar_bytes_imagem(client, modelo_imagem, prompt_final, aspect_ratio)
            resultados[num_cena] = img_bytes
        except Exception as e:
            st.warning(f"Falha na Cena {num_cena}: {e}")
        barra.progress(int((idx / total) * 100), text=f"Processado {idx}/{total}...")

    if resultados:
        st.session_state["imagens_geradas"] = resultados
        status.success("Imagens geradas! Veja abaixo e baixe para usar no gerador de vídeos.")
    else:
        status.error("Não foi possível gerar nenhuma imagem.")

if "imagens_geradas" in st.session_state and st.session_state["imagens_geradas"]:
    imgs = st.session_state["imagens_geradas"]

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for num in sorted(imgs.keys()):
            zf.writestr(f"{num}.png", imgs[num])
    zip_buffer.seek(0)

    st.download_button(
        label="📦 Baixar Todas as Imagens (.ZIP)",
        data=zip_buffer,
        file_name="imagens_cenas.zip",
        mime="application/zip",
        use_container_width=True,
    )

    for num in sorted(imgs.keys()):
        st.markdown(f"**Cena {num} (`{num}.png`)**")
        st.image(imgs[num], use_container_width=True)
        st.download_button(
            label=f"⬇️ Baixar {num}.png",
            data=imgs[num],
            file_name=f"{num}.png",
            mime="image/png",
            key=f"dl_{num}",
        )
