import pickle
import os

import pandas as pd
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

APP_DIR = os.path.dirname(os.path.abspath(__file__))
model_path = os.path.join(APP_DIR, 'model.pkl')
client_path = os.path.join(APP_DIR, '..', 'client')

app = Flask(__name__, static_folder='../client', static_url_path='')
CORS(app)


def load_model_bundle():
    try:
        with open(model_path, 'rb') as f:
            return pickle.load(f), None
    except FileNotFoundError:
        return None, f'Model file not found at {model_path}'
    except Exception as exc:
        return None, f'Failed to load model: {exc}'


bundle, model_load_error = load_model_bundle()
model = bundle.get('model') if bundle else None
label_encoder = bundle.get('label_encoder') if bundle else None
feature_names = bundle.get('feature_names') if bundle else None


@app.route('/', defaults={'path': 'index.html'})
@app.route('/<path:path>')
def serve(path):
    return send_from_directory(client_path, path)


@app.route('/predict', methods=['POST'])
def predict():
    try:
        if model_load_error:
            return jsonify({'error': model_load_error}), 503

        if model is None or label_encoder is None or feature_names is None:
            return jsonify({'error': 'Model bundle is missing required components'}), 503

        data = request.get_json()

        if not data:
            return jsonify({'error': 'No input data provided'}), 400

        required_fields = [
            'cpu_peak', 'cpu_avg', 'variance',
            'pattern', 'duration_hours', 'instance_count'
        ]

        for field in required_fields:
            if field not in data:
                return jsonify({'error': f'Missing field: {field}'}), 400

        # Create DataFrame
        input_df = pd.DataFrame([data])

        # One-hot encode
        input_encoded = pd.get_dummies(input_df)

        # Match training features
        input_encoded = input_encoded.reindex(columns=feature_names, fill_value=0)

        # Predict
        pred_encoded = model.predict(input_encoded)[0]
        pred_proba = model.predict_proba(input_encoded)[0]

        confidence = float(max(pred_proba))
        strategy = label_encoder.inverse_transform([pred_encoded])[0]

        return jsonify({
            'predicted_strategy': strategy,
            'confidence': confidence,
            'probabilities': {
                label_encoder.inverse_transform([i])[0]: float(prob)
                for i, prob in enumerate(pred_proba)
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'model_loaded': model_load_error is None
    })


if __name__ == '__main__':
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)
