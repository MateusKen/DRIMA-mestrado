import random

from lib.models import World, Agent

class InteractionHandler:
    @staticmethod
    def handle_interaction(agent1: Agent, agent2: Agent, delta_p: float):
        """
        Processa a interação entre dois agentes.
        Só agentes randômicos podem ser influenciados
        """

        if agent1.tipo == "D":
            return
        
        for i in range(len(agent1.padrao_movimento)):
            if agent1.padrao_movimento[i] < agent2.padrao_movimento[i]:
                agent1.padrao_movimento[i] += delta_p

        agent1.normalizar_padroes()

    @staticmethod
    def select_delta_p(world: World, neighbor: Agent) -> float:
        if world.delta_p_mode == "Local":
            return neighbor.delta_p
        if neighbor.tipo == "D":
            return world.delta_p_det
        return world.delta_p_rand

    @staticmethod
    def handle_all_interactions(world: World, rng=random):
        updates = []

        for agent in world.agentes:
            if agent.tipo == "D":
                continue
            neighbors = world.get_neighbors(agent)
            if not neighbors:
                continue
            neighbor = rng.choice(neighbors)
            updated_agent = agent.clone()
            InteractionHandler.handle_interaction(
                updated_agent, neighbor, InteractionHandler.select_delta_p(world, neighbor)
            )
            updates.append((agent, updated_agent.padrao_movimento))

        for agent, new_pattern in updates:
            agent.padrao_movimento = new_pattern

    def handle_all_interactions_2(world: World, delta_p: float):
        """
        Aplica interações entre todos os agentes no mundo (modo síncrono).
        """
        
        already_interacted = set()
        for agent in world.agentes:
            if agent.nome in already_interacted:
                continue

            neighbors = world.get_neighbors(agent)
            for neighbor in neighbors:
                # Exemplo: apenas R (randômicos) são influenciados por D
                if agent.tipo == 'R' and neighbor.tipo == 'D':
                    # Esta função não está sendo usada pela main.py,
                    # mas se estivesse, precisaria ser atualizada
                    # para também checar o world.delta_p_mode
                    InteractionHandler.handle_interaction(agent, neighbor, delta_p)
                    already_interacted.add(agent.nome)
                    print(f"{agent.nome} <- {neighbor.nome}")