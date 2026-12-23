"""UN SEGUIDOR AL PIE DE LA LETRA: lee cada sábado las órdenes de la web (el texto, no el código) y las cumple con su dinero.

Si acaba con la misma cartera que la simulación, las órdenes dicen exactamente lo que hay que hacer. Una frase que no entiende es un fallo.
Lo único que sabe por su cuenta son las cuentas del punto 2 (qué es un sexto), el 6 (reparto) y el mínimo de 1.001 €.
"""
import re

import simulacion as Z


class Seguidor(Z.Cartera):
    def __init__(self, capital, indexacion=0.0):
        super().__init__(capital, indexacion)
        self.serie = {}                    # {"sube"/"baja": {"base", "pend", "van"}}
        self.rec = None
        self.debe = False                  # Gamma Global: vendida en un chollazo y sin completar
        self.vendio = False                # ¿vendió algo por el último aviso?
        self.hecho = []

    def _hace(self, que, imp):
        self.hecho.append((que, imp))

    def _sexto(self, d, van, total, todo):
        s = self.serie.get(d)
        if van == 1 or s is None:
            self.serie = {}
            s = self.serie[d] = {"base": total, "pend": 0.0}
        if s["base"] < 1:                  # al empezar no había nada
            s["base"] = total
        s["pend"] += s["base"] / 6
        imp = total if todo else min(s["pend"], total)
        if imp < Z.MINIMO:
            return 0.0
        s["pend"] = 0.0
        return imp

    def cumple(self, ordenes, v):
        """ordenes: lo de reglas.que_toca; v: el viernes que ha cerrado."""
        self.hecho = []
        o = {a: (b, c) for a, b, c in ordenes}
        assert len(o) == len(ordenes), "dos órdenes para lo mismo"
        dia = f"{v:%d-%m-%Y}"
        gamma = "Antes, si Gamma Global no se ha completado desde el chollazo, complétala hasta su 5 %."

        def a_anti(m, texto):
            assert not self.debe or gamma in texto, texto            # la orden tiene que recordarlo
            self.index_a_anti(m, self.debe)
            if self.debe and 0.05 * self.total() - self.x["gamma"] < 1:
                self.debe = False

        def toca(que):
            """(texto) si es una orden de este viernes: SÍ, o COMPRUÉBALO con su fecha."""
            b, c = o.get(que, ("NO", ""))
            assert b in ("SÍ", "NO", "COMPRUÉBALO", "EN MARCHA", "NO SE PUEDE DECIDIR HOY"), (que, b, c)
            return c if b == "SÍ" or b == "COMPRUÉBALO" and (f"Tocaba el {dia}." in c or que == "Tope de Tercio") else None

        c = toca("Venta por el aviso")
        if c:
            if c.startswith("Vende la mitad de la indexación y pásala a ANTIFRÁGIL."):
                m = self.x["index"] / 2
                assert re.search(r"la mitad no llega a 1\.001 €, nada", c), c
                self.vendio = m >= Z.MINIMO
                if self.vendio:
                    a_anti(m, c)
                    self.serie = {}
                    self._hace("venta", m)
            elif c.startswith("Vende la otra mitad de la indexación y pásala a ANTIFRÁGIL:"):
                m = self.x["index"]
                if self.vendio and m >= Z.MINIMO:
                    a_anti(m, c)
                    self._hace("venta 2", m)
            else:
                raise AssertionError(c)
        c = toca("Recompra")
        if c:
            assert c.startswith("Solo si vendiste por el aviso. "), c
            parte = 3 if "Pasa un tercio de ANTIFRÁGIL a la indexación." in c else 2 if "(la mitad de lo que queda en ANTIFRÁGIL)" in c else 1 if "Pasa el resto de ANTIFRÁGIL a la indexación." in c else None
            assert parte, c
            m = self.anti() / parte
            if self.vendio and m >= Z.MINIMO:
                self.anti_a_index(m)
                self._hace("recompra", m)
        c = toca("Gamma Global")
        if c and c.startswith("Chollazo: "):
            mitad = "pasa la mitad a la indexación" in c
            assert mitad or "pasa la otra mitad a la indexación" in c, c
            m = self.x["gamma"] / (2 if mitad else 1)
            if m >= Z.MINIMO:
                self.x["gamma"] -= m
                self.x["index"] += m * (1 - Z.COSTE)
                self._hace("chollazo" if mitad else "chollazo 2", m)
                self.debe = True
            self.rec = None
        # ---- lo de cada mes
        c = toca("Aportación de 1.000 €")
        if c:
            if c.startswith("A la indexación.") or "(a la indexación si no vendiste nada por el aviso)" in c and not self.vendio:
                self.x["index"] += Z.APORTE * (1 - Z.COSTE)
                self._hace("aportación a la indexación", Z.APORTE)
            elif c.startswith("Al bloque de ANTIFRÁGIL que menos pese"):
                self.al_bloque_menor(Z.APORTE)
                self._hace("aportación a ANTIFRÁGIL", Z.APORTE)
            elif re.match(r"Adelanta la del \d\d-\d\d-\d{4}, a la indexación: ", c):
                self.x["index"] += Z.APORTE * (1 - Z.COSTE)
                self._hace("adelanto", Z.APORTE)
            else:
                raise AssertionError(c)
        b, texto = o["Paso de cada mes"]
        c = toca("Paso de cada mes")
        if c:
            m = re.match(r"Bolsa (barata|muy cara): (1/6 de ANTIFRÁGIL a la indexación|todo lo que quede en ANTIFRÁGIL, a la indexación|1/6 de la indexación a ANTIFRÁGIL|"
                         r"toda la indexación que quede, a ANTIFRÁGIL) \(([1-6])\.º de 6\)\.", c)
            assert m and (m.group(1) == "barata") == m.group(2).endswith("a la indexación"), c
            assert m.group(1) == "barata" or "Si no tienes indexación, nada." in c, c
            sube, van, todo = m.group(1) == "barata", int(m.group(3)), m.group(2).startswith("tod")
            if sube:
                self.rec = None
            imp = self._sexto("sube" if sube else "baja", van, self.anti() if sube else self.x["index"], todo)
            if imp and sube:
                self.anti_a_index(imp)
                self._hace("sexto a la indexación", imp)
            elif imp:
                a_anti(imp, c)
                self._hace("sexto a ANTIFRÁGIL", imp)
        elif b == "NO" and "pásalo cuando llegue" in texto and v.weekday() == 4 and v.day <= 7:
            sube = texto.startswith("Bolsa barata")
            resto = self.anti() if sube else self.x["index"]
            if resto >= Z.MINIMO:
                self.anti_a_index(resto) if sube else self.index_a_anti(resto, self.debe)
                self._hace("sexto a la indexación" if sube else "sexto a ANTIFRÁGIL", resto)
        c = toca("Gamma Global")
        if c and not c.startswith("Chollazo: "):
            m = re.match(r"Si no se ha completado desde el chollazo, pasa de la indexación (1/6 de lo que le faltaba al empezar|lo que le falte) para su 5 % \(([1-6])\.º de 6\)\.", c)
            assert m, c
            falta = max(0.0, 0.05 * self.total() - self.x["gamma"]) if self.debe else 0.0
            if m.group(2) == "1" or self.rec is None:
                self.rec = {"base": falta, "pend": 0.0}
            self.rec["pend"] += self.rec["base"] / 6
            imp = min(falta if m.group(1).startswith("lo que") else min(self.rec["pend"], falta), self.x["index"])
            if falta >= 1 and imp >= Z.MINIMO:
                self.rec["pend"] = 0.0
                self.x["index"] -= imp
                self.x["gamma"] += imp * (1 - Z.COSTE)
                self._hace("recupera Gamma", imp)
            if m.group(2) == "6":
                self.debe = False
        c = toca("Tope de Tercio")
        if c:
            m = re.match(r"Si pesa el 20 % o más del total, véndelo hasta el 15 %, a (la indexación|ANTIFRÁGIL)\.", c)
            assert m, c
            if self.x["tercio"] >= 0.20 * self.total():
                imp = self.x["tercio"] - 0.15 * self.total()
                if imp >= Z.MINIMO:
                    self.x["tercio"] -= imp
                    if m.group(1) == "la indexación":
                        self.x["index"] += imp * (1 - Z.COSTE)
                    else:
                        self.entra_en_anti(imp * (1 - Z.COSTE))
                    self._hace("tope de Tercio", imp)
        for a, (b, c) in o.items():
            assert a in ("Venta por el aviso", "Recompra", "Paso de cada mes", "Aportación de 1.000 €", "Gamma Global", "Tope de Tercio", "Parte especulativa", "Fondo de indexación"), a
        return self.hecho
