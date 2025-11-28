from flask import Flask, render_template, request
from flask_socketio import SocketIO, join_room, emit
from jogo_fodinha import PartidaFodinha

app = Flask(__name__)
app.config['SECRET_KEY'] = 'segredo_super_secreto'
socketio = SocketIO(app)

partidas_ativas = {} 
jogadores_na_sala = {} 

@app.route('/')
def index():
    return render_template('index.html')

def enviar_estado_do_jogo(codigo_sala):
    partida = partidas_ativas.get(codigo_sala)
    if not partida: return
    
    prox_nome = "..."
    if 0 <= partida.proximo_a_jogar_index < len(partida.jogadores):
        prox_nome = partida.jogadores[partida.proximo_a_jogar_index].nome
        
    palpite_proibido = -1
    palpites_feitos = [j for j in partida.jogadores if j.palpite != -1]
    todos_menos_um_palpitaram = len(palpites_feitos) == len(partida.jogadores) - 1
    
    if todos_menos_um_palpitaram and partida.jogadores[partida.dealer_index].nome == prox_nome:
        soma_atual = sum(j.palpite for j in palpites_feitos)
        palpite_proibido = partida.rodada_atual - soma_atual

    # Estado Geral agora inclui o VIRA
    estado_geral = {
        'rodada': partida.rodada_atual,
        'num_cartas': len(partida.jogadores[0].mao) if partida.jogadores[0].mao else partida.rodada_atual,
        'proximo_a_jogar': prox_nome,
        'naipe_vasa': partida.naipe_vasa,
        'palpite_proibido': palpite_proibido,
        'vira': str(partida.vira) if partida.vira else None, # Envia o Vira como string
        'placar': [
            {
                'nome': j.nome, 
                'vidas': j.vidas, 
                'vasas_ganhas': j.vasas_ganhas, 
                'palpite': j.palpite
            } for j in partida.jogadores
        ]
    }

    todos_palpitaram = len(palpites_feitos) == len(partida.jogadores)
    eh_rodada_1_palpite = (partida.rodada_atual == 1 and not todos_palpitaram)

    for jogador in partida.jogadores:
        mao_visual = []
        cartas_na_testa = {} 

        if eh_rodada_1_palpite:
            mao_visual = ["CARTA SECRETA"]
            for p in partida.jogadores:
                if p.nome != jogador.nome and p.mao:
                    cartas_na_testa[p.nome] = str(p.mao[0])
                else:
                    cartas_na_testa[p.nome] = "?"
        else:
            mao_visual = [str(c) for c in jogador.mao]
            cartas_na_testa = {}

        emit('atualizar_mao', {
            'sua_mao': mao_visual,
            'nome_jogador': jogador.nome,
            'cartas_r1': cartas_na_testa, 
            'estado': estado_geral
        }, room=jogador.nome)

    emit('atualizar_estado_global', estado_geral, room=codigo_sala)

def avancar_dealer_e_rodada(partida, codigo_sala):
    partida.calcular_pontuacao()
    
    if partida.verificar_fim_do_jogo():
        vencedor = next((j.nome for j in partida.jogadores if j.vidas > 0), "Ninguém")
        emit('jogo_finalizado', {'vencedor': vencedor}, room=codigo_sala)
        return

    partida.rodada_atual += 1
    
    dealer_atual = partida.jogadores[partida.dealer_index]
    try:
        idx_orig = partida.jogadores_originais.index(dealer_atual)
    except ValueError:
        idx_orig = 0
        
    novo_dealer = None
    count = 0
    curr = (idx_orig + 1) % len(partida.jogadores_originais)
    while count < len(partida.jogadores_originais):
        candidato = partida.jogadores_originais[curr]
        if candidato in partida.jogadores: 
            novo_dealer = candidato
            break
        curr = (curr + 1) % len(partida.jogadores_originais)
        count += 1
    
    if novo_dealer:
        partida.dealer_index = partida.jogadores.index(novo_dealer)
    
    partida.iniciar_nova_rodada()
    
    emit('nova_rodada', {
        'rodada': partida.rodada_atual, 
        'dealer': novo_dealer.nome if novo_dealer else "?"
    }, room=codigo_sala)
    
    enviar_estado_do_jogo(codigo_sala)

# --- Sockets ---

@socketio.on('entrar_sala')
def on_entrar_sala(data):
    nome = data.get('username')
    sala = data.get('room')
    if sala not in jogadores_na_sala: jogadores_na_sala[sala] = []
        
    if len(jogadores_na_sala[sala]) < 8:
        join_room(sala)
        join_room(nome)
        if nome not in jogadores_na_sala[sala]: jogadores_na_sala[sala].append(nome)
        emit('status_sala', {'jogadores': jogadores_na_sala[sala]}, room=sala)
        if len(jogadores_na_sala[sala]) >= 3 and sala not in partidas_ativas:
            emit('partida_pronta', {}, room=sala)
    else:
        emit('erro', {'msg': 'Sala cheia.'})

@socketio.on('iniciar_partida')
def on_iniciar_partida(data):
    sala = data.get('room')
    if sala in partidas_ativas: return
    nomes = jogadores_na_sala.get(sala, [])
    if len(nomes) < 3: return
    partida = PartidaFodinha(nomes)
    partidas_ativas[sala] = partida
    partida.rodada_atual = 1
    partida.iniciar_nova_rodada()
    enviar_estado_do_jogo(sala)

@socketio.on('enviar_palpite')
def on_enviar_palpite(data):
    sala = data.get('room')
    nome = data.get('username')
    palpite = int(data.get('palpite'))
    
    partida = partidas_ativas.get(sala)
    if not partida: return
    
    jogador = next((j for j in partida.jogadores if j.nome == nome), None)
    if not jogador: return
    
    jogador_vez = partida.jogadores[partida.proximo_a_jogar_index]
    if jogador.nome != jogador_vez.nome:
        emit('erro', {'msg': f'Não é sua vez! Aguarde {jogador_vez.nome}.'}, room=nome)
        return

    palpites_feitos = [j for j in partida.jogadores if j.palpite != -1]
    if len(palpites_feitos) == len(partida.jogadores) - 1: 
        soma = sum(j.palpite for j in palpites_feitos)
        if soma + palpite == partida.rodada_atual:
            emit('erro', {'msg': f'Soma proibida ({partida.rodada_atual}).'}, room=nome)
            return

    jogador.palpite = palpite
    partida.proximo_a_jogar_index = (partida.proximo_a_jogar_index + 1) % len(partida.jogadores)
    
    if all(j.palpite != -1 for j in partida.jogadores):
        partida.proximo_a_jogar_index = (partida.dealer_index + 1) % len(partida.jogadores)
        quem_comeca = partida.jogadores[partida.proximo_a_jogar_index].nome
        
        if partida.rodada_atual == 1:
            for j in partida.jogadores:
                if j.mao:
                    emit('revelar_minha_carta', {'carta': str(j.mao[0])}, room=j.nome)
        
        emit('iniciar_jogadas', {'proximo': quem_comeca, 'msg': 'Todos palpitaram!'}, room=sala)

    enviar_estado_do_jogo(sala)

@socketio.on('jogar_carta')
def on_jogar_carta(data):
    sala = data.get('room')
    nome = data.get('username')
    carta_str = data.get('carta')
    partida = partidas_ativas.get(sala)
    if not partida: return
    
    jogador_vez = partida.jogadores[partida.proximo_a_jogar_index]
    if jogador_vez.nome != nome:
        emit('erro', {'msg': 'Não é sua vez!'}, room=nome)
        return
    
    carta_obj = next((c for c in jogador_vez.mao if str(c) == carta_str), None)
    if not carta_obj: return
    
    if partida.naipe_vasa:
        # Se for jogar naipe diferente, verifica se tem o naipe da vasa
        if carta_obj.naipe != partida.naipe_vasa:
             # EXCETO se a carta jogada for uma MANILHA! Manilha pode ser jogada a qualquer momento ("atravessar")
             # Porém, regra de ouro do Truco/Fodinha: seguir naipe é obrigatório se não for usar trunfo?
             # No Fodinha, seguir naipe é prioridade. Se você tem naipe, tem que jogar.
             # Se a Manilha é de outro naipe, você só pode jogar se NÃO tiver o naipe da vasa,
             # OU se a regra permitir manilha sobrepor a obrigação.
             # Regra comum: Obrigatório seguir naipe. Manilha do naipe da vasa é super forte.
             # Manilha de outro naipe só pode ser jogada se você não tiver o naipe da vasa.
             if partida.tem_naipe(jogador_vez, partida.naipe_vasa):
                 emit('erro', {'msg': f'Siga o naipe: {partida.naipe_vasa}!'}, room=nome)
                 return
    else:
        partida.naipe_vasa = carta_obj.naipe
        
    jogador_vez.mao.remove(carta_obj)
    partida.mesa_atual[jogador_vez] = carta_obj
    emit('carta_jogada_na_mesa', {'nome': nome, 'carta': carta_str}, room=sala)
    
    if len(partida.mesa_atual) == len(partida.jogadores):
        vencedor = partida.determinar_vencedor_vasa()
        vencedor.vasas_ganhas += 1
        partida.vasas_na_rodada += 1
        emit('vasa_encerrada', {'vencedor': vencedor.nome}, room=sala)
        partida.mesa_atual = {}
        partida.naipe_vasa = None
        partida.proximo_a_jogar_index = partida.jogadores.index(vencedor)
        
        if partida.vasas_na_rodada == partida.rodada_atual:
            avancar_dealer_e_rodada(partida, sala)
        else:
            enviar_estado_do_jogo(sala)
    else:
        partida.proximo_a_jogar_index = (partida.proximo_a_jogar_index + 1) % len(partida.jogadores)
        enviar_estado_do_jogo(sala)

if __name__ == '__main__':
    socketio.run(app, debug=True, allow_unsafe_werkzeug=True, port=5001)