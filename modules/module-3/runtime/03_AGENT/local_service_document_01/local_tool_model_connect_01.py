"""服务端模型连接，不返回密钥或供应商错误正文。"""
import json
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError


class ModelRequestError(ValueError):
    """Safe diagnostic code; never includes response body, URL or credentials."""
    def __init__(self, code, message, diagnostic=None):
        super().__init__(message)
        self.code = code
        self.diagnostic = diagnostic or {}


class ModelResult(dict):
    """JSON object with non-content usage metadata for callers that need it."""
    def __init__(self, value, usage=None):
        super().__init__(value)
        self.usage = usage or {}


def _safe_usage(envelope):
    usage=envelope.get('usage') if isinstance(envelope,dict) else None
    if not isinstance(usage,dict):return {}
    safe={key:usage[key] for key in ('prompt_tokens','completion_tokens','total_tokens')
          if type(usage.get(key)) is int and 0<=usage[key]<=1_000_000_000}
    details=usage.get('completion_tokens_details')
    if isinstance(details,dict) and type(details.get('reasoning_tokens')) is int:
        value=details['reasoning_tokens']
        if 0<=value<=1_000_000_000:safe['reasoning_tokens']=value
    return safe


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _response_shape(envelope):
    """Only structural facts and allowlisted finish reasons; never provider content."""
    shape={'envelope_type':type(envelope).__name__}
    if not isinstance(envelope,dict):return shape
    choices=envelope.get('choices')
    shape['choices_type']=type(choices).__name__
    if not isinstance(choices,list):return shape
    shape['choices_count']=len(choices)
    if not choices:return shape
    choice=choices[0]
    shape['first_choice_type']=type(choice).__name__
    if not isinstance(choice,dict):return shape
    reason=choice.get('finish_reason')
    shape['finish_reason']=reason if reason in ('stop','length','content_filter','tool_calls','function_call') else ('missing' if reason is None else 'other')
    message=choice.get('message')
    shape['message_type']=type(message).__name__
    if isinstance(message,dict):
        content=message.get('content')
        shape['content_type']=type(content).__name__
        if isinstance(content,str):shape['content_chars']=len(content)
        for key in ('reasoning_content','reasoning'):
            if isinstance(message.get(key),str):shape[key+'_chars']=len(message[key])
    return shape


def _is_local_ollama(config):
    parsed = urlsplit(config['base_url'])
    return (
        config.get('provider') == 'ollama'
        and config.get('allow_insecure_local_http') is True
        and parsed.scheme == 'http'
        and parsed.hostname == '192.168.124.29'
        and parsed.port == 11434
        and parsed.path.rstrip('/') in ('/v1', '/v1/chat/completions')
        and parsed.username is None and parsed.password is None
        and not parsed.query and not parsed.fragment
    )


def load_config(path):
    import os
    from pathlib import Path
    path = Path(os.environ.get('AIQUOTE_MODEL_CONFIG') or path)
    try:
        # Only full-line comments are supported; URL strings containing // stay intact.
        text = path.read_text(encoding='utf-8-sig')
        data = json.loads('\n'.join(line for line in text.splitlines()
                                    if not line.lstrip().startswith('//')))
    except (OSError, ValueError):
        if not path.is_file() and all(os.environ.get(k) for k in
                ('AIQUOTE_MODEL_BASE_URL', 'AIQUOTE_MODEL_API_KEY', 'AIQUOTE_MODEL_NAME')):
            data = {'base_url': os.environ['AIQUOTE_MODEL_BASE_URL'],
                    'api_key': os.environ['AIQUOTE_MODEL_API_KEY'],
                    'model': os.environ['AIQUOTE_MODEL_NAME']}
        else:
            raise ValueError('请检查服务端模型连接配置文件') from None
    if not isinstance(data, dict):
        raise ValueError('模型连接配置须为JSON对象')
    if not all(isinstance(data.get(k), str) and data[k].strip() for k in ('base_url','api_key','model')):
        raise ValueError('请填写服务端模型URL、Key和模型名称')
    try:
        parsed = urlsplit(data['base_url'])
        parsed.port  # Validate malformed ports before accepting any endpoint.
        local_ollama = _is_local_ollama(data)
    except ValueError:
        raise ValueError('模型基础地址格式错误') from None
    if (not parsed.hostname or parsed.username is not None or parsed.password is not None
            or parsed.query or parsed.fragment
            or (parsed.scheme != 'https' and not local_ollama)):
        raise ValueError('模型基础地址须为HTTPS；仅显式启用的指定内网Ollama地址允许HTTP')
    return data


def request_json(config, system, content):
    base = config['base_url'].rstrip('/')
    url = base if base.endswith('/chat/completions') else base + '/chat/completions'
    data = {'model': config['model'], 'messages': [{'role':'system','content':system}, {'role':'user','content':content}],
            'response_format': {'type':'json_object'}, 'max_tokens': 6500, 'stream':False}
    request = Request(url, data=json.dumps(data).encode(), headers={'Content-Type':'application/json','Authorization':'Bearer '+config['api_key']})
    try:
        local_ollama = _is_local_ollama(config)
        handlers = (NoRedirect(), ProxyHandler({})) if local_ollama else (NoRedirect(),)
        timeout_limit = 600 if local_ollama else 180
        with build_opener(*handlers).open(request, timeout=max(10,min(int(config.get('timeout_seconds',60)),timeout_limit))) as response:
            raw = response.read(3*1024*1024+1)
        if len(raw) > 3*1024*1024:
            raise ModelRequestError('response_too_large', '模型响应过大，请拆分资料')
        try:
            envelope = json.loads(raw)
        except (UnicodeError, json.JSONDecodeError):
            raise ModelRequestError('response_json_invalid', '模型响应不是有效JSON') from None
        if isinstance(envelope,dict) and envelope.get('success') is False:
            # 某些兼容网关使用HTTP 200包装业务失败；不能当作模型成功。
            vendor_message=str(envelope.get('message','')).lower()
            if any(word in vendor_message for word in ('apikey','api key','unauthorized','authentication')):
                raise ModelRequestError('gateway_auth_failed', '模型网关拒绝API Key，请在本地配置中核对授权。未采用任何识别结果')
            raise ModelRequestError('gateway_business_failed', '模型网关返回业务失败，请核对模型权限、额度及接口兼容性')
        if isinstance(envelope,dict) and 'choices' not in envelope and isinstance(envelope.get('data'),dict):
            envelope=envelope['data']
        shape=_response_shape(envelope)
        usage=_safe_usage(envelope)
        if usage:shape['usage']=usage
        if (shape.get('first_choice_type')!='dict' or shape.get('message_type')!='dict'
                or shape.get('content_type')!='str'):
            raise ModelRequestError('response_envelope_invalid', '模型返回格式不符合要求，未采用本次结果',shape)
        choice = envelope['choices'][0]
        if choice.get('finish_reason') != 'stop':
            raise ModelRequestError('response_incomplete', '模型响应未完整结束，请减少资料量后重试',shape)
        try:
            result = json.loads(choice['message']['content'])
        except (TypeError, json.JSONDecodeError):
            raise ModelRequestError('content_json_invalid', '模型正文不是有效JSON对象') from None
        if not isinstance(result, dict):
            raise ModelRequestError('content_not_object', '模型未返回JSON对象')
        return ModelResult(result,usage)
    except HTTPError as error:
        raise ModelRequestError(f'http_{error.code}', f'模型服务返回HTTP {error.code}，请检查地址、授权、额度或JSON输出兼容性',{'http_status':error.code}) from None
    except (URLError, TimeoutError):
        raise ModelRequestError('transport_failed', '模型服务连接失败或超时，请检查网络及配置') from None
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise ModelRequestError('response_envelope_invalid', '模型返回格式不符合要求，未采用本次结果') from None
