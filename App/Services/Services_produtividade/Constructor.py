import re
import unicodedata

import streamlit as st


class Constructor:
    def indicator_card(
        self,
        titulo="Título",
        valor=0,
        delta=0,
        help="",
        hover="",
        key=None,
        accent=None,
        delta_color="normal",
    ):
        if key is None:
            titulo_normalizado = unicodedata.normalize("NFKD", str(titulo))
            titulo_normalizado = titulo_normalizado.encode("ascii", "ignore").decode()
            titulo_normalizado = re.sub(r"[^a-zA-Z0-9]+", "_", titulo_normalizado.lower())
            key = f"indicator_{titulo_normalizado.strip('_')}"

        with st.container(border=True, key=key):
            st.metric(
                label=titulo,
                value=valor,
                delta=delta,
                delta_color=delta_color,
                help=None if hover else help,
                border=True,
            )

            if hover:
                hover_text = (
                    hover.replace("\\", "\\\\")
                    .replace('"', '\\"')
                    .replace("\n", "\\A ")
                )
                st.html(
                    f"""
                    <style>
                    .st-key-{key} {{
                        position: relative;
                        isolation: isolate;
                    }}
                    .st-key-{key}:hover {{
                        z-index: 999999;
                    }}
                    .st-key-{key}:hover::after {{
                        content: "{hover_text}";
                        position: absolute;
                        z-index: 999999;
                        top: calc(100% + 8px);
                        left: 50%;
                        transform: translateX(-50%);
                        width: max-content;
                        max-width: 360px;
                        padding: 8px 10px;
                        border: 1px solid rgba(128, 128, 128, 0.35);
                        border-radius: 8px;
                        background: var(--secondary-background-color, #ffffff) !important;
                        background-color: var(--secondary-background-color, #ffffff) !important;
                        background-image: none !important;
                        opacity: 1 !important;
                        backdrop-filter: none !important;
                        -webkit-backdrop-filter: none !important;
                        color: var(--st-text-color);
                        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.28);
                        isolation: isolate;
                        font-size: 13px;
                        line-height: 1.9;
                        white-space: pre-line;
                        pointer-events: none;
                    }}
                    </style>
                    """
                )

            if accent:
                if accent == "danger":
                    accent_css = "rgba(239, 68, 68, 0.10)"
                    accent_border = "rgba(239, 68, 68, 0.35)"
                else:
                    accent_css = "rgba(34, 197, 94, 0.10)"
                    accent_border = "rgba(34, 197, 94, 0.35)"

                st.html(
                    f"""
                    <style>
                    .st-key-{key} {{
                        background: {accent_css};
                        border: 1px solid {accent_border};
                        border-radius: 10px;
                    }}
                    </style>
                    """
                )



