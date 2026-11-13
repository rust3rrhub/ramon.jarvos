import shutil, py_compile, sys

P = "actions/browser_control.py"
raw = open(P, encoding="utf-8", newline="").read()
nl = "\r\n" if "\r\n" in raw else "\n"
t = raw.replace(nl, "\n")
if "LABELI18N7" in t:
    sys.exit("Ya estaba aplicado. No hago nada.")

a = "    async def smart_click(self, description: str) -> str:\n"
b = "    async def smart_type(self, description: str, text: str) -> str:\n"
c = "    async def new_tab("
if t.count(a) != 1 or t.count(b) != 1 or t.count(c) != 1:
    sys.exit("No encontre los bloques esperados. No cambie nada.")

shutil.copyfile(P, P + ".bak11")
t = t.replace(a, "    async def _smart_click_one(self, description: str) -> str:\n", 1)
t = t.replace(b, "    async def _smart_type_one(self, description: str, text: str) -> str:\n", 1)

new = '''    # LABELI18N7: equivalent button/field names as (es, en, pt)
    _LABELS = (
        ("redactar", "compose", "escrever"),
        ("enviar", "send", "enviar"),
        ("responder", "reply", "responder"),
        ("reenviar", "forward", "encaminhar"),
        ("buscar", "search", "pesquisar"),
        ("guardar", "save", "salvar"),
        ("cancelar", "cancel", "cancelar"),
        ("aceptar", "accept", "aceitar"),
        ("siguiente", "next", "seguinte"),
        ("anterior", "previous", "anterior"),
        ("descartar", "discard", "descartar"),
        ("borrador", "draft", "rascunho"),
        ("borradores", "drafts", "rascunhos"),
        ("bandeja de entrada", "inbox", "caixa de entrada"),
        ("enviados", "sent", "enviados"),
        ("archivar", "archive", "arquivar"),
        ("eliminar", "delete", "excluir"),
        ("configuracion", "settings", "configuracoes"),
        ("configuración", "settings", "configurações"),
        ("ajustes", "settings", "configurações"),
        ("iniciar sesion", "sign in", "entrar"),
        ("iniciar sesión", "sign in", "entrar"),
        ("cerrar sesion", "sign out", "sair"),
        ("cerrar sesión", "sign out", "sair"),
        ("asunto", "subject", "assunto"),
        ("para", "to", "para"),
        ("destinatarios", "recipients", "destinatarios"),
        ("adjuntar", "attach", "anexar"),
        ("compartir", "share", "compartilhar"),
        ("descargar", "download", "baixar"),
        ("abrir", "open", "abrir"),
        ("cerrar", "close", "fechar"),
    )

    async def _label_variants(self, page, description: str) -> list:
        """The requested label plus its es/en/pt equivalents, page language first."""
        d = (description or "").strip()
        key = d.lower()
        group = next((g for g in self._LABELS if key in g), None)
        if not group:
            return [d]
        try:
            lang = str(await page.evaluate("document.documentElement.lang || ''")).lower()[:2]
        except Exception:
            lang = ""
        first = {"es": 0, "en": 1, "pt": 2}.get(lang)
        out = []
        if first is not None:
            out.append(group[first])
        out.append(d)
        out.extend(group)
        seen, res = set(), []
        for x in out:
            if x.lower() not in seen:
                seen.add(x.lower())
                res.append(x)
        return res

    async def smart_click(self, description: str) -> str:
        page = await self._get_page()
        tried = []
        for term in await self._label_variants(page, description):
            res = await self._smart_click_one(term)
            if res.startswith("Clicked"):
                if term.lower() != (description or "").strip().lower():
                    res += f" (equivalent of '{description}')"
                return res
            tried.append(term)
        return f"Could not find element: '{description}' (tried: {', '.join(tried)})"

    async def smart_type(self, description: str, text: str) -> str:
        page = await self._get_page()
        tried = []
        for term in await self._label_variants(page, description):
            res = await self._smart_type_one(term, text)
            if res.startswith("Typed"):
                if term.lower() != (description or "").strip().lower():
                    res += f" (equivalent of '{description}')"
                return res
            tried.append(term)
        return f"Could not find input: '{description}' (tried: {', '.join(tried)})"

'''
t = t.replace(c, new + c, 1)

open(P, "w", encoding="utf-8", newline="").write(t.replace("\n", nl))
try:
    py_compile.compile(P, doraise=True)
    print("Listo y compila.")
except Exception as e:
    shutil.copyfile(P + ".bak11", P)
    print("Error de sintaxis, restaure el original:", e)
