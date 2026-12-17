class Agent:
    def __init__(self, nome, tipo, padrao_movimento, posicao, delta_p):
        self.nome = nome
        self.tipo = tipo
        self.padrao_movimento = padrao_movimento
        self.posicao = posicao
        self.delta_p = delta_p # delta_p local do agente
    def clone(self):
        return Agent(
            nome=self.nome,
            tipo=self.tipo,
            padrao_movimento=self.padrao_movimento.copy(),
            posicao=self.posicao,
            delta_p=self.delta_p
        )
    
    def normalizar_padroes(self):
        total = sum(self.padrao_movimento)
        if total == 0: return
        self.padrao_movimento = [p / total for p in self.padrao_movimento]

    def __repr__(self):
        return f"Agent({self.nome}, tipo={self.tipo}, pos={self.posicao})"
