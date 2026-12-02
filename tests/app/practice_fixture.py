"""Synthetic deterministic provider for integration tests; never learning-effect evidence."""
import json

from slidemate.llm.mock import MockProvider

SOURCE = 'Projection onto a line preserves that line and maps perpendicular vectors to zero.'


def provider():
    def respond(request):
        data = json.loads(request.messages[0].text)
        if request.tag == 'curator':
            value = {'concepts': [{'id': 'projection', 'title': 'Projection', 'definition': 'Retains the component on a line.',
                                   'page': 1, 'objective': 'Explain what projection does to a perpendicular vector.',
                                   'evidence': [{'page': 1, 'quote': SOURCE}]}]}
        elif request.tag == 'questioner':
            value = {'tasks': []}
            for kind in data['kinds']:
                task = {'kind': kind, 'bloom': 'analyze',
                        'question': 'What happens to a vector perpendicular to the projection line? Justify your prediction.',
                        'reference_answer': 'The perpendicular component maps to zero because orthogonal projection retains only the component on the line.',
                        'rubric': [{'label': 'Prediction', 'expected': 'The image is the zero vector.'},
                                   {'label': 'Reasoning', 'expected': 'The retained component on the line is zero.'}],
                        'anticipated_misconceptions': [{'id': 'flip', 'statement': 'Projection flips the perpendicular direction.'}],
                        'evidence': [{'page': 1, 'quote': SOURCE}]}
                if kind == 'diagnose':
                    task.update(stimulus='Projection flips a perpendicular vector. Its image is the negative of the input.', planted_misconception_id='flip')
                value['tasks'].append(task)
        elif request.tag == 'critic':
            value = {k: True for k in ('bloom_ok', 'own_words_ok', 'diagnostic_ok', 'grounded_ok')}
            value['feedback'] = 'Synthetic passing review.'
        elif request.tag == 'assessor':
            answer = data['answer']
            label = 'nonattempt' if 'tell me' in answer.lower() else ('uncertain' if 'unclear' in answer.lower() else ('understood' if 'zero' in answer.lower() else 'misconception'))
            status = {'nonattempt': 'missing', 'uncertain': 'uncertain', 'understood': 'met', 'misconception': 'incorrect'}[label]
            value = {'label': label, 'criteria': [{'index': i, 'status': status, 'quote': answer[:100] if status in ('met', 'incorrect') else ''}
                                                 for i in range(len(data['task']['rubric']))],
                     'misconception_id': 'flip' if label == 'misconception' else None,
                     'quote': answer[:100] if label == 'misconception' else '',
                     'focus': 'Distinguish projection from reflection.', 'feedback': 'Reconsider your prediction.'}
        elif request.tag == 'tutor_hint':
            value = {'kind': data['hint_kind'], 'hint': {1: 'Inspect the projection rule on slide 1. Which component does it retain?',
                     2: 'How much of a perpendicular vector lies along the projection line?',
                     3: 'Separate the input into its parallel and perpendicular components. Retain the parallel part.'}[data['hint_index']]}
        elif request.tag == 'tutor_explanation':
            value = {'explanation': data['task']['reference_answer'] + ' See slide 1.'}
        else:
            raise AssertionError(request.tag)
        return json.dumps(value)
    return MockProvider({'*': respond}, model='synthetic-practice-fixture')


def chat_gateway(key='SYNTHETIC_SHARED_SERVER_KEY'):
    """Local HTTP fixture exercises the real shared Chat Completions adapter."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from slidemate.llm.base import Request, Message
    scripted = provider()
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def do_POST(self):
            if self.path != '/v1/chat/completions' or self.headers.get('Authorization') != 'Bearer ' + key:
                self.send_error(401); return
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            calls.append(body)
            system = body['messages'][0]['content']
            tag = next((tag for word, tag in [('Curator', 'curator'), ('Questioner', 'questioner'),
                       ('Pedagogy Critic', 'critic'), ('Assessor', 'assessor')]
                        if system.startswith('You are the ' + word)), None)
            if system.startswith('You are the Tutor'):
                tag = 'tutor_explanation' if 'writing the worked explanation' in system else 'tutor_hint'
            if tag:
                request = Request(system, tuple(Message(m['role'], m['content']) for m in body['messages'][1:]), tag=tag)
                answer = scripted.complete(request).text
            else:
                answer = 'Synthetic course answer. ' + key
            result = {'model': body['model'], 'choices': [{'finish_reason': 'stop', 'message': {'content': answer}}]}
            raw = json.dumps(result).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, calls
