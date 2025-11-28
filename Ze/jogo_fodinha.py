import random

class Carta:
    # Ordem sequencial padrão para definir quem é a próxima manilha
    # 2 é baixo, A é alto. Ciclo: ... K -> A -> 2
    ORDEM = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']
    
    # Força dos naipes para Manilha (Truco: Paus > Copas > Espadas > Ouros)
    FORCA_NAIPE = {'Paus': 4, 'Copas': 3, 'Espadas': 2, 'Ouros': 1}

    def __init__(self, naipe, valor):
        self.naipe = naipe
        self.valor = valor

    def __repr__(self):
        return f"{self.valor} de {self.naipe}"
    
    def __eq__(self, other):
        return self.valor == other.valor and self.naipe == other.naipe

    @property
    def indice_valor(self):
        try:
            return self.ORDEM.index(self.valor)
        except ValueError:
            return -1

class Baralho:
    NAIPES = ['Ouros', 'Espadas', 'Copas', 'Paus']
    VALORES = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']

    def __init__(self):
        self.cartas = []
        self.resetar()

    def resetar(self):
        self.cartas = [Carta(n, v) for n in self.NAIPES for v in self.VALORES]

    def embaralhar(self):
        random.shuffle(self.cartas)

    def retirar_uma(self):
        if self.cartas:
            return self.cartas.pop()
        return None

    def distribuir(self, num_cartas):
        mao = []
        for _ in range(num_cartas):
            if self.cartas:
                mao.append(self.cartas.pop())
        return mao

class Jogador:
    def __init__(self, nome):
        self.nome = nome
        self.vidas = 5 
        self.mao = []
        self.palpite = -1
        self.vasas_ganhas = 0

    def __repr__(self):
        return f"{self.nome} ({self.vidas} vidas)"

class PartidaFodinha:
    def __init__(self, nomes_jogadores):
        self.jogadores = [Jogador(nome) for nome in nomes_jogadores]
        self.jogadores_originais = self.jogadores[:] 
        self.baralho = Baralho()
        self.rodada_atual = 0 
        self.dealer_index = 0
        self.mesa_atual = {} 
        self.naipe_vasa = None
        self.proximo_a_jogar_index = 0
        self.vasas_na_rodada = 0
        self.vira = None # A carta que define a manilha

    def tem_naipe(self, jogador, naipe):
        return any(c.naipe == naipe for c in jogador.mao)

    def iniciar_nova_rodada(self):
        self.jogadores = [j for j in self.jogadores if j.vidas > 0]
        if len(self.jogadores) <= 1: return False 

        self.baralho.resetar()
        self.baralho.embaralhar()
        
        # 1. Define o Vira (retira do baralho ANTES de distribuir)
        self.vira = self.baralho.retirar_uma()
        
        # 2. Distribui cartas
        cartas_para_dar = self.rodada_atual
        if cartas_para_dar * len(self.jogadores) > (52 - 1): # -1 do vira
            cartas_para_dar = 1 
        
        for jogador in self.jogadores:
            jogador.mao = self.baralho.distribuir(cartas_para_dar)
            jogador.palpite = -1
            jogador.vasas_ganhas = 0
            
        self.vasas_na_rodada = 0
        self.mesa_atual = {}
        self.naipe_vasa = None
        
        self.proximo_a_jogar_index = (self.dealer_index + 1) % len(self.jogadores)
        
        return True

    def determinar_vencedor_vasa(self):
        if not self.mesa_atual or not self.vira: return None

        # Identifica qual valor é a Manilha (Vira + 1)
        idx_vira = self.vira.indice_valor
        idx_manilha = (idx_vira + 1) % len(Carta.ORDEM)
        valor_manilha = Carta.ORDEM[idx_manilha]

        melhor_carta = None
        vencedor = None

        # Função auxiliar para calcular pontuação absoluta da carta na vasa
        def pontuacao_carta(carta):
            # 1. É Manilha? (Pontuação máxima: 200 + Força do Naipe)
            if carta.valor == valor_manilha:
                return 200 + Carta.FORCA_NAIPE.get(carta.naipe, 0)
            
            # 2. Segue o naipe da vasa? (Pontuação média: 100 + Valor da carta)
            if self.naipe_vasa and carta.naipe == self.naipe_vasa:
                return 100 + carta.indice_valor
            
            # 3. Carta comum de outro naipe (Pontuação baixa: Valor da carta)
            # Geralmente perde para o naipe da vasa, mas serve para comparação entre descartes se necessário
            return carta.indice_valor

        for jogador, carta in self.mesa_atual.items():
            score = pontuacao_carta(carta)
            
            # Inicializa ou substitui se pontuação for maior
            if melhor_carta is None:
                melhor_carta = (carta, score)
                vencedor = jogador
            else:
                _, melhor_score = melhor_carta
                if score > melhor_score:
                    melhor_carta = (carta, score)
                    vencedor = jogador
        
        return vencedor

    def calcular_pontuacao(self):
        for jogador in self.jogadores:
            diff = abs(jogador.vasas_ganhas - jogador.palpite)
            if diff > 0:
                jogador.vidas -= diff
                if jogador.vidas < 0: jogador.vidas = 0

    def verificar_fim_do_jogo(self):
        vivos = [j for j in self.jogadores if j.vidas > 0]
        return len(vivos) <= 1