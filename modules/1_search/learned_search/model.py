"""Three-class MiniLM cross-encoder used by the v6 experiment."""
from pathlib import Path

import numpy as np
import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer

LABELS = ('supported', 'contradicted', 'unknown')
MAX_TOKENS = 384


class PairClassifier(nn.Module):
    def __init__(self, base_model: str | Path):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(str(base_model), local_files_only=True)
        self.head = nn.Sequential(nn.Dropout(.1), nn.Linear(self.encoder.config.hidden_size, 3))
        for parameter in self.encoder.parameters():
            parameter.requires_grad = False
        for layer in self.encoder.encoder.layer[-2:]:
            for parameter in layer.parameters():
                parameter.requires_grad = True

    def forward(self, batch):
        hidden = self.encoder(**batch).last_hidden_state
        mask = batch['attention_mask'].unsqueeze(-1)
        return self.head((hidden * mask).sum(1) / mask.sum(1).clamp(min=1))


def tokenize(tokenizer, queries, texts):
    return tokenizer(queries, texts, padding=True, truncation='only_second',
                     max_length=MAX_TOKENS, return_tensors='pt')


class CrossEncoder:
    def __init__(self, base_model, checkpoint, batch_size=8):
        self.tokenizer = AutoTokenizer.from_pretrained(str(base_model), local_files_only=True)
        self.model = PairClassifier(base_model)
        self.model.load_state_dict(torch.load(checkpoint, map_location='cpu', weights_only=True))
        self.model.eval()
        self.batch_size = batch_size

    def predict(self, query, texts):
        if not texts:
            return np.empty((0, len(LABELS)), dtype=np.float32)
        if len(self.tokenizer.encode(query, add_special_tokens=False)) > 96:
            raise ValueError('Please shorten the query to at most 96 model tokens.')
        chunks = []
        with torch.inference_mode():
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start:start + self.batch_size]
                inputs = tokenize(self.tokenizer, [query] * len(batch), batch)
                chunks.append(torch.softmax(self.model(inputs), dim=1).numpy())
        return np.concatenate(chunks)
