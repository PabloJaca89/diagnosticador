"""UN SEGUIDOR AL PIE DE LA LETRA: lee cada sábado las órdenes de la web (el texto, no el código) y las cumple con su dinero.

Si acaba con la misma cartera que la simulación, las órdenes dicen exactamente lo que hay que hacer. Una frase que no entiende es un fallo.
Lo único que sabe por su cuenta son las cuentas del punto 2 (qué es 1/6), el 6 (reparto), el mínimo de 1.001 € y cuánto ha vendido por el aviso.
"""
import re

import simulacion as Z

FILAS = ("Venta por el aviso", "Compra fuerte", "Vuelta a la indexación", "Paso de cada mes", "Aportación de 1.000 €", "Tope de Tercio", "Parte especulativa", "Fondo de indexación")


class Seguidor(Z.Cartera):
    def __init__(self, capital, indexacion=0.0, pias=0.0):
        super().__init__(capital, indexacion, pias)
        self.serie = {}                    # {"sube"/"baja": {"base", "pend"}}
        self.vendio = False                # ¿vendió algo por el último aviso?
        self.fuera = 0.0                   # cuánto de eso no ha vuelto
        self.hecho = []

    def _hace(self, que, imp):
        self.hecho.append((que, imp))

    def _sexto(self, d, van, total, todo, pias=0.0):
        s = self.serie.get(d)
        if van == 1 or s is None:
            self.serie = {}
            s = self.serie[d] = {"base": total, "pend": 0.0}
        if s["base"] < 1:                  # al empezar no había nada
            s["base"] = total
        s["pend"] += s["base"] / 6
        imp = total + pias if todo else min(s["pend"], total)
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
            fondos, toda = self.x["index"], self.indexacion()
            if c.startswith("Vende la mitad de la indexación y pásala a ANTIFRÁGIL. Si la mitad no llega a 1.001 €, véndela toda; si toda no llega, o no tienes, nada. "):
                assert " La mitad es de los fondos; el PIAS se vende con el resto, o ya si se vende toda." in c, c
                m = fondos / 2 if fondos / 2 >= Z.MINIMO else toda
                parte = fondos / 2 >= Z.MINIMO
                self.vendio, self.fuera = m >= Z.MINIMO, 0.0
            elif c.startswith("Vende el resto de la indexación y pásalo a ANTIFRÁGIL: es el segundo mes con aviso. Si no te queda, nada."):
                assert " El PIAS también." in c, c
                m, parte = toda, False
            else:
                raise AssertionError(c)
            if self.vendio and m >= Z.MINIMO:
                self.index_a_anti(m) if parte else self.toda_a_anti()
                self.fuera += m
                self.serie = {}
                self._hace("venta", m)
        c = toca("Compra fuerte")
        if c:
            q = re.match(r"Pasa (1/3 de ANTIFRÁGIL|la mitad de lo que quede en ANTIFRÁGIL|todo lo que quede en ANTIFRÁGIL), a la indexación \(([123])\.º de 3\): (hay 40 puntos o más y la bolsa no está muy cara|"
                         r"la compra está empezada y el S&P 500 está por encima de su media de 40 semanas)\. Si no llega a 1\.001 €, nada(: se suma al mes siguiente)?\. ", c)
            assert q and {"1": "1/3", "2": "la mitad", "3": "todo"}[q.group(2)] == q.group(1).split(" de ")[0].split(" lo ")[0] and (q.group(2) == "3") == (q.group(4) is None), c
            m = self.anti() / {"1": 3, "2": 2, "3": 1}[q.group(2)]
            if m >= Z.MINIMO:
                self.anti_a_index(m)
                self._hace("compra fuerte", m)
            self.vendio, self.fuera, self.serie = False, 0.0, {}       # punto 4: sustituye a la vuelta pendiente y al paso empezado
        c = toca("Vuelta a la indexación")
        if c:
            m = re.match(r"Solo si vendiste por el aviso\. Pasa (1/3 de|la mitad de|todo) (ANTIFRÁGIL|lo que quede en ANTIFRÁGIL|lo que vendiste por el aviso|"
                         r"lo que vendiste por el aviso y aún no ha vuelto), a la indexación \(([123])\.º de 3\): el S&P 500 está por encima de su media de 40 semanas\. ", c)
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
            assert sube or ((" El PIAS también." in c) if todo else (" El PIAS no: se vende entero con el último 1/6." in c)), c
            imp = self._sexto("sube" if sube else "baja", van, self.anti() if sube else self.x["index"], todo, 0.0 if sube else self.x["pias"])
            if imp and sube:
                self.anti_a_index(imp)
                self._hace("sexto a la indexación", imp)
            elif imp:
                self.toda_a_anti() if todo else self.index_a_anti(imp)
                self._hace("sexto a ANTIFRÁGIL", imp)
        elif b == "NO" and "pásalo cuando llegue" in texto and v.weekday() == 4 and v.day <= 7:
            sube = texto.startswith("Bolsa barata")
            resto = self.anti() if sube else self.indexacion()
            if resto >= Z.MINIMO:
                self.anti_a_index(resto) if sube else self.toda_a_anti()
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
