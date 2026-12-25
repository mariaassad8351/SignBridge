# Training code (Keras)

| Step | File | What it does |
|---|---|---|
| 1 | `data.py` | Reads the hand points, removes bad photos, makes turned copies |
| 2 | `model.py` | The neural network and `model.fit()` |
| 3 | `train_and_test.py` | Trains the 3 trials. Tests each time on a student the model never saw |
| 4 | `convert.py` | Turns the model into a small TensorFlow Lite file for the Raspberry Pi |
| 5 | `confusion_matrix.py` | Draws which signs get mixed up |

**The 4 lines to know in `model.py`**

| Code | Meaning |
|---|---|
| `Dense(128, activation="relu")` | A layer of 128 neurons |
| `Dropout(0.3)` | Switches off 30% of the neurons while training, so the model does not memorize |
| `model.fit(...)` | This is the training |
| `EarlyStopping(...)` | Stops when the model stops getting better, and keeps the best one |

## Run it

It needs Python 3.10 to 3.12. Open the main project folder in VS Code, then in the terminal:

```bash
pip install -r training_keras/requirements.txt
python training_keras/train_and_test.py
python training_keras/convert.py
python training_keras/confusion_matrix.py
tensorboard --logdir training_keras/logs
```


