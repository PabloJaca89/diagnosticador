"""UN SEGUIDOR AL PIE DE LA LETRA: lee cada sábado las órdenes de la web (el texto, no el código) y las cumple con su dinero.

Si acaba con la misma cartera que la simulación, las órdenes dicen exactamente lo que hay que hacer. Una frase que no entiende es un fallo.
Lo único que sabe por su cuenta es el punto 8 de las INSTRUCCIONES (el reparto dentro de ANTIFRÁGIL). Todo lo demás se lo tiene que decir la web.
"""
import re

import simulacion as Z

FILAS = ("Orden del mes", "Aportación de 1.000 €", "Tope de Tercio", "Parte especulativa", "Fondo de indexación")
PARTE = {"un sexto": 6, "un quinto": 5, "un cuarto": 4, "un tercio": 3, "la mitad": 2, "todo": 1}
MIN = " Si no llega a 1.001 €, este mes nada."
NADA = " Si no tienes indexación, nada."


class Seguidor(Z.Cartera):
    def __init__(self, capital, indexacion=0.0, pias=0.0):
        super().__init__(capital, indexacion, pias)
        self.hecho = []

    def _vende(self, que, m, toda):
        """De la indexación a ANTIFRÁGIL: m €, o toda, con el PIAS."""
        m = self.indexacion() if toda else min(m, self.x["index"])
        if m >= Z.MINIMO:
            self.toda_a_anti() if toda else self.index_a_anti(m)
            self.hecho.append((que, m))

    def _compra(self, m):
        if m >= Z.MINIMO:
            self.anti_a_index(m)
            self.hecho.append(("compra", m))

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

        # ---- la aportación entra antes de calcular la orden del mes
        c = toca("Aportación de 1.000 €")
        if c:
            if c == f"A la indexación. Tocaba el {dia}.":
                self.x["index"] += Z.APORTE * (1 - Z.COSTE)
                self.hecho.append(("aportación a la indexación", Z.APORTE))
            elif c == f"Al bloque de ANTIFRÁGIL que menos pese. Tocaba el {dia}.":
                self.al_bloque_menor(Z.APORTE)
                self.hecho.append(("aportación a ANTIFRÁGIL", Z.APORTE))
            else:
                raise AssertionError(c)
        # ---- la orden del mes
        comprar = False
        b, texto = o["Orden del mes"]
        c = toca("Orden del mes")
        if c:
            fin = c.removesuffix(f" Tocaba el {dia}.")
            suman = self.indexacion() + self.anti()
            if c.startswith("Vende indexación por la mitad de lo que suman la indexación y ANTIFRÁGIL, y pásala a ANTIFRÁGIL; si tienes esa cantidad o menos, véndela toda, con el PIAS (1.º de 2). Hay peligro: "):
                assert fin.endswith(NADA + MIN), c
                self._vende("peligro", suman / 2, self.indexacion() <= suman / 2)
            elif c.startswith("Vende toda la indexación que te quede, con el PIAS, y pásala a ANTIFRÁGIL (2.º de 2). Hay peligro: "):
                assert fin.endswith(NADA + MIN), c
                self._vende("peligro", 0, True)
            elif q := re.match(r"Pasa (un sexto|un quinto|un cuarto|un tercio|la mitad) de (tus|lo que te quede en tus) fondos de indexación a ANTIFRÁGIL \(mes ([1-5]) de 6\)\. La bolsa está en burbuja: ", c):
                assert PARTE[q.group(1)] == 7 - int(q.group(3)) and (q.group(2) == "tus") == (q.group(3) == "1") and fin.endswith(" El PIAS no se toca: se vende entero el último mes." + NADA + MIN), c
                self._vende("burbuja", self.x["index"] / PARTE[q.group(1)], False)
            elif c.startswith("Pasa toda la indexación que te quede, con el PIAS, a ANTIFRÁGIL (mes 6 de 6). La bolsa está en burbuja: "):
                assert fin.endswith("poco a poco." + NADA + MIN), c
                self._vende("burbuja", 0, True)
            elif q := re.match(r"Pasa a ANTIFRÁGIL (?:(un cuarto|un tercio|la mitad) de|(todo)) lo que (sobra|siga sobrando) en la indexación \(mes ([1-4]) de 4\)\. La bolsa está muy cara: ", c):
                assert PARTE[q.group(1) or q.group(2)] == 5 - int(q.group(4)) and (q.group(3) == "sobra") == (q.group(4) == "1"), c
                assert fin.endswith(" Sobra lo que pase de un tercio de lo que suman la indexación y ANTIFRÁGIL; si no pasa, nada. El PIAS no se toca." + MIN), c
                self._vende("muy cara", (self.indexacion() - suman / 3) / PARTE[q.group(1) or q.group(2)], False)
            elif q := re.match(r"Pasa (?:(un tercio|la mitad) de ANTIFRÁGIL|(la mitad) de lo que quede en ANTIFRÁGIL|(todo) lo que quede en ANTIFRÁGIL) a la indexación \(mes ([1-3]) de ([23])\)\. (?:La bolsa |La compra ya está empezada )", c):
                n = PARTE[q.group(1) or q.group(2) or q.group(3)]
                assert n == int(q.group(5)) + 1 - int(q.group(4)) and bool(q.group(1)) == (q.group(4) == "1") and fin.endswith(" Si no tienes nada en ANTIFRÁGIL, nada." + MIN), c
                comprar = True
                self._compra(self.anti() / n)
            else:
                raise AssertionError(c)
        elif b == "NO" and " Si algo no se pasó por no llegar a 1.001 €, pásalo cuando llegue." in texto and Z.primer_viernes(v):
            if " La bolsa sigue en burbuja y los 6 meses ya se ordenaron." in texto:
                self._vende("burbuja", 0, True)
            else:
                assert " La compra ya se ordenó entera." in texto, texto
                self._compra(self.anti())
        c = toca("Tope de Tercio")
        if c and Z.primer_viernes(v):
            m = re.fullmatch(r"Si pesa el 20 % o más del total, véndelo hasta el 15 %, a (la indexación|ANTIFRÁGIL)\.", c)
            assert m and (m.group(1) == "la indexación" or not comprar), c
            if self.x["tercio"] >= 0.20 * self.total():
                imp = self.x["tercio"] - 0.15 * self.total()
                if imp >= Z.MINIMO:
                    self.x["tercio"] -= imp
                    if m.group(1) == "la indexación":
                        self.x["index"] += imp * (1 - Z.COSTE)
                    else:
                        self.entra_en_anti(imp * (1 - Z.COSTE))
                    self.hecho.append(("tope de Tercio", imp))
        return self.hecho
