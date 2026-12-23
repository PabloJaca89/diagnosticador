"""UN SEGUIDOR AL PIE DE LA LETRA: lee cada sábado las órdenes de la web (el texto, no el código) y las cumple con su dinero.

Si acaba con la misma cartera que la simulación, las órdenes dicen exactamente lo que hay que hacer. Una frase que no entiende es un fallo.
Lo único que sabe por su cuenta son las cuentas del punto 2 (qué es 1/6), el 6 (reparto), el mínimo de 1.001 € y cuánto ha vendido por el aviso.
"""
import re

import simulacion as Z

FILAS = ("Venta por el aviso", "Vuelta a la indexación", "Paso de cada mes", "Aportación de 1.000 €", "Tope de Tercio", "Parte especulativa", "Fondo de indexación")


class Seguidor(Z.Cartera):
    def __init__(self, capital, indexacion=0.0):
        super().__init__(capital, indexacion)
        self.serie = {}                    # {"sube"/"baja": {"base", "pend"}}
        self.vendio = False                # ¿vendió algo por el último aviso?
        self.fuera = 0.0                   # cuánto de eso no ha vuelto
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
        assert set(o) <= set(FILAS), set(o) - set(FILAS)
        dia = f"{v:%d-%m-%Y}"

        def toca(que):
            """El texto, si es una orden de este viernes."""
            b, c = o.get(que, ("NO", ""))
            assert b in ("SÍ", "NO", "COMPRUÉBALO", "NO SE PUEDE DECIDIR HOY"), (que, b, c)
            if b == "SÍ":
                assert re.search(r" Tocaba el \d\d-\d\d-\d{4}\.$", c), c
            return c if b == "SÍ" and c.endswith(f" Tocaba el {dia}.") or b == "COMPRUÉBALO" else None

        c = toca("Venta por el aviso")
        if c:
            tengo = self.x["index"]
            if c.startswith("Vende la mitad de la indexación y pásala a ANTIFRÁGIL. Si la mitad no llega a 1.001 €, véndela toda; si toda no llega, o no tienes, nada. "):
                m = tengo / 2 if tengo / 2 >= Z.MINIMO else tengo
                self.vendio, self.fuera = m >= Z.MINIMO, 0.0
            elif c.startswith("Vende el resto de la indexación y pásalo a ANTIFRÁGIL: es el segundo mes con aviso. Si no te queda, nada."):
                m = tengo
            else:
                raise AssertionError(c)
            if self.vendio and m >= Z.MINIMO:
                self.index_a_anti(m)
                self.fuera += m
                self.serie = {}
                self._hace("venta", m)
        c = toca("Vuelta a la indexación")
        if c:
            m = re.match(r"Solo si vendiste por el aviso\. Pasa (1/3 de|la mitad de|todo) (ANTIFRÁGIL|lo que quede en ANTIFRÁGIL|lo que vendiste por el aviso|"
                         r"lo que vendiste por el aviso y aún no ha vuelto), a la indexación \(([123])\.º de 3\): ", c)
            assert m and ("1/3 de", "la mitad de", "todo")[int(m.group(3)) - 1] == m.group(1) and (m.group(3) == "1") == (m.group(2) in ("ANTIFRÁGIL", "lo que vendiste por el aviso")), c
            if self.vendio:
                imp = (self.anti() if m.group(2).endswith("ANTIFRÁGIL") else min(self.fuera, self.anti())) / {"1/3 de": 3, "la mitad de": 2, "todo": 1}[m.group(1)]
                if imp >= Z.MINIMO:
                    self.anti_a_index(imp)
                    self.fuera = max(0.0, self.fuera - imp)
                    self._hace("vuelta", imp)
        # ---- aportación
        c = toca("Aportación de 1.000 €")
        if c:
            if c.startswith("A la indexación.") or "(a la indexación si no vendiste nada por el aviso)" in c and not self.vendio:
                self.x["index"] += Z.APORTE * (1 - Z.COSTE)
                self._hace("aportación a la indexación", Z.APORTE)
            elif c.startswith("Al bloque de ANTIFRÁGIL que menos pese"):
                self.al_bloque_menor(Z.APORTE)
                self._hace("aportación a ANTIFRÁGIL", Z.APORTE)
            else:
                raise AssertionError(c)
        # ---- paso por el ECY
        b, texto = o["Paso de cada mes"]
        c = toca("Paso de cada mes")
        if c:
            m = re.match(r"Bolsa (barata|muy cara): (1/6 de ANTIFRÁGIL a la indexación|todo lo que quede en ANTIFRÁGIL, a la indexación|1/6 de la indexación a ANTIFRÁGIL|"
                         r"toda la indexación que quede, a ANTIFRÁGIL) \(([1-6])\.º de 6\)\.", c)
            assert m and (m.group(1) == "barata") == m.group(2).endswith("a la indexación"), c
            assert m.group(1) == "barata" or "Si no tienes indexación, nada." in c, c
            sube, van, todo = m.group(1) == "barata", int(m.group(3)), m.group(2).startswith("tod")
            imp = self._sexto("sube" if sube else "baja", van, self.anti() if sube else self.x["index"], todo)
            if imp and sube:
                self.anti_a_index(imp)
                self._hace("sexto a la indexación", imp)
            elif imp:
                self.index_a_anti(imp)
                self._hace("sexto a ANTIFRÁGIL", imp)
        elif b == "NO" and "pásalo cuando llegue" in texto and v.weekday() == 4 and v.day <= 7:
            sube = texto.startswith("Bolsa barata")
            resto = self.anti() if sube else self.x["index"]
            if resto >= Z.MINIMO:
                self.anti_a_index(resto) if sube else self.index_a_anti(resto)
                self._hace("sexto a la indexación" if sube else "sexto a ANTIFRÁGIL", resto)
        c = toca("Tope de Tercio")
        if c and v.weekday() == 4 and v.day <= 7:
            m = re.fullmatch(r"Si pesa el 20 % o más del total, véndelo hasta el 15 %, a (la indexación|ANTIFRÁGIL)\.( \(A la indexación si no vendiste nada por el aviso\.\))?", c)
            assert m, c
            if self.x["tercio"] >= 0.20 * self.total():
                imp = self.x["tercio"] - 0.15 * self.total()
                if imp >= Z.MINIMO:
                    self.x["tercio"] -= imp
                    if m.group(1) == "la indexación" or m.group(2) and not self.vendio:
                        self.x["index"] += imp * (1 - Z.COSTE)
                    else:
                        self.entra_en_anti(imp * (1 - Z.COSTE))
                    self._hace("tope de Tercio", imp)
        return self.hecho
