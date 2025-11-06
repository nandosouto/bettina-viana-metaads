import os
import hashlib
import time
import requests
from flask import Flask, request, jsonify
import logging
import uuid
from datetime import datetime

# Configuração de logging mais detalhado
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# --- CONFIGURAÇÕES DO META ADS ---
PIXEL_ID = os.environ.get('META_PIXEL_ID', '1192269896087841')
ACCESS_TOKEN = os.environ.get('META_ACCESS_TOKEN', 'EAAZAmkqQZCtKABPZB9rjwXMcROTkw5q3enPlqgdy5ZCWsU7A8osOPCEJ6qaXccsFA1MMO59BeZAPniAAF3lCpNAgqSwwCyAiEgCOB7UYfAFbZCbZCmcnm9Q7gBS0fy3KJCEaufcd1AdMqtkvaSxAGIieiqm6M4vbs4fqy2heAeWXf6UX9RqPgi52DQcX892LgZDZD')
META_API_URL = f'https://graph.facebook.com/v18.0/{PIXEL_ID}/events'

def hash_data(data):
    """Função para hashear os dados do usuário com SHA-256 (requisito do Meta)."""
    if data is None or data == "":
        return None
    return hashlib.sha256(str(data).lower().strip().encode('utf-8')).hexdigest()

def send_event_to_meta(event_name, user_data, properties=None, context=None, event_time=None, event_source_url=None, utm_params=None):
    """Monta e envia um evento para a API de Conversões do Meta (Facebook)."""
    if not ACCESS_TOKEN:
        logger.error("ACCESS_TOKEN não configurado. Não é possível enviar eventos para o Meta.")
        return None
    if not PIXEL_ID:
        logger.error("PIXEL_ID não configurado. Não é possível enviar eventos para o Meta.")
        return None
    
    try:
        # Gera um event_id único
        event_id = str(uuid.uuid4())
        
        # Usa o timestamp do evento se fornecido, senão usa o tempo atual
        if event_time is None:
            event_time = int(time.time())
        else:
            # Se o timestamp vier em milissegundos, converte para segundos
            if event_time > 1e10:
                event_time = int(event_time / 1000)
            else:
                event_time = int(event_time)
        
        # Prepara user_data para Meta (com hash SHA-256)
        meta_user_data = {}
        
        # Email (hasheado)
        if user_data.get('email'):
            meta_user_data['em'] = hash_data(user_data['email'])
        
        # Phone (hasheado)
        if user_data.get('phone'):
            meta_user_data['ph'] = hash_data(user_data['phone'])
        
        # External ID (hasheado)
        if user_data.get('external_id'):
            meta_user_data['external_id'] = hash_data(str(user_data['external_id']))
        
        # IP e User Agent (não hasheados)
        if context:
            if context.get('ip'):
                meta_user_data['client_ip_address'] = context['ip']
            if context.get('user_agent'):
                meta_user_data['client_user_agent'] = context['user_agent']
        
        # Prepara custom_data (propriedades do evento)
        custom_data = {}
        if properties:
            if properties.get('value') is not None:
                custom_data['value'] = float(properties['value'])
            if properties.get('currency'):
                custom_data['currency'] = properties['currency']
            if properties.get('content_id'):
                custom_data['content_ids'] = [str(properties['content_id'])]
            if properties.get('content_type'):
                custom_data['content_type'] = properties['content_type']
            if properties.get('content_name'):
                custom_data['content_name'] = properties['content_name']
            if properties.get('price') is not None:
                custom_data['price'] = float(properties['price'])
            if properties.get('num_items') is not None:
                custom_data['num_items'] = int(properties['num_items'])
            if properties.get('status'):
                custom_data['status'] = properties['status']
        
        # Monta o evento para Meta
        event_payload = {
            'event_name': event_name,
            'event_time': event_time,
            'event_id': event_id,
            'action_source': 'website',
            'user_data': meta_user_data,
            'custom_data': custom_data if custom_data else {}
        }
        
        # Adiciona event_source_url se fornecido
        if event_source_url:
            event_payload['event_source_url'] = event_source_url
        
        # Adiciona UTM parameters se fornecidos
        if utm_params:
            event_payload['custom_data']['utm_source'] = utm_params.get('utm_source', '')
            event_payload['custom_data']['utm_medium'] = utm_params.get('utm_medium', '')
            event_payload['custom_data']['utm_campaign'] = utm_params.get('utm_campaign', '')
            event_payload['custom_data']['utm_content'] = utm_params.get('utm_content', '')
            event_payload['custom_data']['utm_term'] = utm_params.get('utm_term', '')
        
        # Payload final para Meta API (access_token vai na URL)
        meta_payload = {
            'data': [event_payload]
        }
        
        # Adiciona access_token como parâmetro na URL
        url_with_token = f"{META_API_URL}?access_token={ACCESS_TOKEN}"
        
        logger.info(f"Preparando para enviar evento '{event_name}' para o Meta")
        logger.info(f"Payload do evento: {meta_payload}")
        
        response = requests.post(url_with_token, json=meta_payload)
        
        logger.info(f"Resposta da API do Meta para {event_name}:")
        logger.info(f"Status Code: {response.status_code}")
        logger.info(f"Resposta: {response.text}")
        
        if response.status_code != 200:
            logger.error(f"Erro ao enviar evento para o Meta. Status: {response.status_code}")
            logger.error(f"Detalhes do erro: {response.text}")
        else:
            response_data = response.json()
            if response_data.get('events_received', 0) > 0:
                logger.info(f"Evento '{event_name}' enviado com sucesso para o Meta")
            else:
                logger.warning(f"Evento '{event_name}' pode não ter sido recebido pelo Meta")
        
        return response
        
    except Exception as e:
        logger.error(f"Erro ao enviar evento '{event_name}': {str(e)}")
        raise

def prepare_user_data(payload):
    """Prepara o objeto user_data para a API do Meta, mantendo dados originais para hash posterior."""
    user_data = {}
    
    try:
        # Extrai os dados do usuário do payload
        data = payload.get('data', {})
        user = data.get('user', {}) if data else payload.get('user', {})
        
        if not user:
            logger.error("Dados do usuário não encontrados no payload")
            return None
        
        # Log detalhado para debug
        logger.info("Dados completos do payload:")
        logger.info(f"Payload: {payload}")
        
        # Extrai os dados do usuário (mantém originais para hash na função de envio)
        email = user.get("email")
        phone = user.get("phone") or user.get("phone_number")
        user_id = user.get("id")
        
        # Adiciona dados originais (serão hasheados na função de envio)
        if email:
            user_data['email'] = email
        
        if phone:
            user_data['phone'] = phone
        
        if user_id:
            user_data['external_id'] = str(user_id)
        
        # Verifica se temos pelo menos um identificador
        if not user_data:
            logger.error("Nenhum dado de identificação do usuário encontrado")
            return None
        
        return user_data
        
    except Exception as e:
        logger.error(f"Erro ao preparar dados do usuário: {e}")
        return None

def prepare_context(payload):
    """Prepara o contexto do evento (IP, user_agent, etc.)."""
    context = {}
    
    # Tenta obter IP do payload ou do request
    ip = payload.get('ip') or request.remote_addr
    if ip:
        context['ip'] = ip
    
    # User agent padrão se não fornecido
    context['user_agent'] = request.headers.get('User-Agent', 'Meta-Webhook-Tracker/1.0')
    
    return context

def extract_utm_params(payload):
    """Extrai parâmetros UTM do payload ou do request."""
    utm_params = {}
    
    # Tenta obter UTM do payload
    if payload.get('utm_source'):
        utm_params['utm_source'] = payload.get('utm_source')
    if payload.get('utm_medium'):
        utm_params['utm_medium'] = payload.get('utm_medium')
    if payload.get('utm_campaign'):
        utm_params['utm_campaign'] = payload.get('utm_campaign')
    if payload.get('utm_content'):
        utm_params['utm_content'] = payload.get('utm_content')
    if payload.get('utm_term'):
        utm_params['utm_term'] = payload.get('utm_term')
    
    # Tenta obter UTM dos query parameters do request
    if request.args.get('utm_source'):
        utm_params['utm_source'] = request.args.get('utm_source')
    if request.args.get('utm_medium'):
        utm_params['utm_medium'] = request.args.get('utm_medium')
    if request.args.get('utm_campaign'):
        utm_params['utm_campaign'] = request.args.get('utm_campaign')
    if request.args.get('utm_content'):
        utm_params['utm_content'] = request.args.get('utm_content')
    if request.args.get('utm_term'):
        utm_params['utm_term'] = request.args.get('utm_term')
    
    return utm_params if utm_params else None

# Inicializa a aplicação Flask
app = Flask(__name__)

@app.route('/webhook', methods=['POST'])
def meta_webhook():
    """Endpoint principal que recebe os dados da casa de apostas (Bettina Bet)."""
    payload = request.get_json()
    
    # Log do payload recebido para debug
    logger.info(f"Payload recebido: {payload}")
    
    if not payload:
        logger.error("Requisição inválida, JSON esperado.")
        return jsonify({"error": "Requisição inválida, JSON esperado."}), 400
    
    # Verificar se event está presente
    event_type = payload.get('event')
    if not event_type:
        logger.error("O campo 'event' é obrigatório.")
        return jsonify({"error": "O campo 'event' é obrigatório."}), 400
    
    logger.info(f"Processando evento: {event_type}")
    
    # Prepara os dados do usuário
    user_data = prepare_user_data(payload)
    if not user_data:
        logger.error("Dados de usuário insuficientes para rastreamento.")
        return jsonify({"error": "Dados de usuário insuficientes para rastreamento."}), 400
    
    # Prepara o contexto (IP, user_agent)
    context = prepare_context(payload)
    
    # Extrai parâmetros UTM
    utm_params = extract_utm_params(payload)
    
    # Lógica para disparar eventos com base no event_type
    try:
        # Evento UserRegistered - Novo usuário cadastrado
        if event_type == 'UserRegistered':
            data = payload.get('data', {})
            user = data.get('user', {})
            
            logger.info(f"Processando UserRegistered para usuário ID: {user.get('id')}")
            
            # Extrai timestamp de created_at
            event_timestamp = None
            if user.get('created_at'):
                try:
                    dt = datetime.fromisoformat(user['created_at'].replace('Z', '+00:00'))
                    event_timestamp = int(dt.timestamp())
                except:
                    pass
            
            # CompleteRegistration - usuário completou o cadastro
            properties = {
                'status': 'success',
                'content_type': 'registration',
                'content_name': 'User Registration',
                'value': 0,
                'currency': 'BRL'
            }
            
            send_event_to_meta('CompleteRegistration', user_data, properties, context, event_timestamp, utm_params=utm_params)
            logger.info("Evento 'CompleteRegistration' enviado para o Meta")
            
            # ViewContent - visualização da página de registro
            view_properties = {
                'content_type': 'registration_page',
                'content_name': 'Registration Success',
                'value': 0,
                'currency': 'BRL'
            }
            send_event_to_meta('ViewContent', user_data, view_properties, context, event_timestamp, utm_params=utm_params)
            logger.info("Evento 'ViewContent' enviado para o Meta")
        
        # Evento EmailConfirmed - E-mail confirmado
        elif event_type == 'EmailConfirmed':
            data = payload.get('data', {})
            user = data.get('user', {})
            
            logger.info(f"Processando EmailConfirmed para usuário ID: {user.get('id')}")
            
            # Extrai timestamp de confirmed_at
            event_timestamp = None
            if payload.get('data', {}).get('confirmed_at'):
                try:
                    dt = datetime.fromisoformat(payload['data']['confirmed_at'].replace('Z', '+00:00'))
                    event_timestamp = int(dt.timestamp())
                except:
                    pass
            
            # CompleteRegistration - confirmação de e-mail completa o registro
            properties = {
                'status': 'success',
                'content_type': 'email_confirmation',
                'content_name': 'Email Confirmed',
                'value': 0,
                'currency': 'BRL'
            }
            
            send_event_to_meta('CompleteRegistration', user_data, properties, context, event_timestamp, utm_params=utm_params)
            logger.info("Evento 'CompleteRegistration' enviado para o Meta")
        
        # Evento DepositGenerated - QR Code PIX gerado
        elif event_type == 'DepositGenerated':
            data = payload.get('data', {})
            deposit = data.get('deposit', {})
            user = data.get('user', {})
            
            amount = deposit.get('amount')
            currency = 'BRL'
            deposit_id = deposit.get('unique_id')
            
            if not amount:
                raise ValueError("Valor do depósito ausente ou inválido")
            
            logger.info(f"Processando DepositGenerated - Amount: {amount}, Currency: {currency}")
            
            # Extrai timestamp de created_at
            event_timestamp = None
            if deposit.get('created_at'):
                try:
                    dt = datetime.fromisoformat(deposit['created_at'].replace('Z', '+00:00'))
                    event_timestamp = int(dt.timestamp())
                except:
                    pass
            
            # AddToCart - usuário adicionou depósito ao carrinho
            add_to_cart_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(deposit_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Created',
                'num_items': 1,
                'status': 'pending'
            }
            
            send_event_to_meta('AddToCart', user_data, add_to_cart_properties, context, event_timestamp, utm_params=utm_params)
            logger.info("Evento 'AddToCart' enviado para o Meta")
            
            # InitiateCheckout - usuário iniciou o processo de checkout (QR Code gerado)
            checkout_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(deposit_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Checkout',
                'num_items': 1,
                'status': 'pending'
            }
            
            send_event_to_meta('InitiateCheckout', user_data, checkout_properties, context, event_timestamp, utm_params=utm_params)
            logger.info("Evento 'InitiateCheckout' enviado para o Meta")
        
        # Evento DepositMade - Depósito confirmado como pago
        elif event_type == 'DepositMade':
            data = payload.get('data', {})
            deposit = data.get('deposit', {})
            user = data.get('user', {})
            
            amount = deposit.get('amount')
            currency = 'BRL'
            deposit_id = deposit.get('unique_id')
            is_first_deposit = deposit.get('first_deposit', False)
            
            if not amount:
                raise ValueError("Valor do depósito ausente ou inválido")
            
            logger.info(f"Processando DepositMade - Amount: {amount}, Currency: {currency}, First Deposit: {is_first_deposit}")
            
            # Extrai timestamp de created_at
            event_timestamp = None
            if deposit.get('created_at'):
                try:
                    dt = datetime.fromisoformat(deposit['created_at'].replace('Z', '+00:00'))
                    event_timestamp = int(dt.timestamp())
                except:
                    pass
            
            # Purchase - depósito foi pago (evento principal de conversão)
            purchase_properties = {
                'value': float(amount),
                'currency': currency,
                'content_id': str(deposit_id or ''),
                'content_type': 'deposit',
                'content_name': 'Deposit Payment',
                'price': float(amount),
                'num_items': 1,
                'status': 'completed'
            }
            
            send_event_to_meta('Purchase', user_data, purchase_properties, context, event_timestamp, utm_params=utm_params)
            logger.info("Evento 'Purchase' enviado para o Meta")
            
            # Evento personalizado para primeiro depósito
            if is_first_deposit:
                logger.info("Primeiro depósito detectado! Enviando evento personalizado FirstDeposit")
                
                first_deposit_properties = {
                    'value': float(amount),
                    'currency': currency,
                    'content_id': str(deposit_id or ''),
                    'content_type': 'first_deposit',
                    'content_name': 'First Deposit Payment',
                    'price': float(amount),
                    'status': 'completed',
                    'num_items': 1
                }
                
                # Envia evento personalizado FirstDeposit
                send_event_to_meta('FirstDeposit', user_data, first_deposit_properties, context, event_timestamp, utm_params=utm_params)
                logger.info("Evento personalizado 'FirstDeposit' enviado para o Meta")
        
        else:
            logger.warning(f"Tipo de evento não reconhecido: {event_type}")
            return jsonify({"error": f"Tipo de evento não reconhecido: {event_type}"}), 400
        
        logger.info(f"Eventos para '{event_type}' processados com sucesso.")
        return jsonify({"status": "success", "message": f"Eventos para '{event_type}' processados."}), 200
    
    except ValueError as ve:
        logger.error(f"Erro de validação de dados para evento {event_type}: {ve}")
        return jsonify({"error": f"Erro de validação de dados: {ve}"}), 400
    except Exception as e:
        logger.error(f"Erro inesperado ao processar evento {event_type}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({"error": f"Erro interno do servidor: {e}"}), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Endpoint para verificar se o serviço está funcionando."""
    return jsonify({
        "status": "healthy",
        "service": "Meta Ads Tracking Webhook",
        "pixel_id": PIXEL_ID
    }), 200

if __name__ == '__main__':
    app.run(debug=False, port=8080, host='0.0.0.0')

