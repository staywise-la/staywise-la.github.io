"""Full-query multi-task MiniLM classifier; learn syntax in final encoder layers."""
import torch
import numpy as np
from torch import nn
from transformers import AutoModel
TOPICS=['pets','parking','kitchen']
STATES=['absent','preferred','required']

class QueryModel(nn.Module):
    def __init__(self,base,train_layers=2):
        super().__init__();self.encoder=AutoModel.from_pretrained(str(base),local_files_only=True)
        self.dropout=nn.Dropout(.1);self.heads=nn.ModuleList([nn.Linear(self.encoder.config.hidden_size,3) for _ in TOPICS]+[nn.Linear(self.encoder.config.hidden_size,2)])
        for p in self.encoder.parameters():p.requires_grad=False
        if train_layers:
            for layer in self.encoder.encoder.layer[-train_layers:]:
                for p in layer.parameters():p.requires_grad=True
    def forward(self,batch):
        h=self.encoder(**batch).last_hidden_state;m=batch['attention_mask'].unsqueeze(-1);x=self.dropout((h*m).sum(1)/m.sum(1).clamp(min=1))
        return [head(x) for head in self.heads]

def targets(rows):
    return np.array([[2 if t in r['required'] else 1 if t in r['preferred'] else 0 for t in TOPICS]+[int(r['unsupported'])] for r in rows],dtype=np.int64)

def tokenize(tok,texts):
    encoded=tok(texts,padding=True,truncation=False,return_tensors='pt')
    if encoded['input_ids'].shape[1]>128:raise ValueError('Query exceeds 128 tokens; do not silently truncate requirements.')
    return encoded

def states(model,tok,texts,batch_size=32):
    model.eval();out=[]
    with torch.inference_mode():
        for start in range(0,len(texts),batch_size):out.append(torch.stack([p.argmax(1) for p in model(tokenize(tok,texts[start:start+batch_size]))],dim=1).cpu().numpy())
    return np.concatenate(out) if out else np.empty((0,4),dtype=np.int64)

def parsed(values):
    return [dict(requirements=[t for i,t in enumerate(TOPICS) if r[i]==2],preferences=[t for i,t in enumerate(TOPICS) if r[i]==1],unsupported=bool(r[3]),needs_clarification=bool(r[3] or not any(r[:3]==2))) for r in values]
