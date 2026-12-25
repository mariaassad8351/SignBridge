"""Step 2. The neural network, and how it is trained."""
import os
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"            # hide TensorFlow's start-up messages
import tensorflow as tf
from tensorflow.keras import layers


def build_model():
    model = tf.keras.Sequential([
        layers.Input(shape=(63,)),                  # 21 hand points x (x, y, z)
        layers.GaussianNoise(0.015),                # tiny random changes, only while training
        layers.Dense(128, activation="relu"),
        layers.Dropout(0.3),                        # switches off 30% of the neurons, only while training
        layers.Dense(64, activation="relu"),
        layers.Dropout(0.2),
        layers.Dense(10, activation="softmax"),     # one probability for each sign
    ])
    model.compile(optimizer="adam",
                  loss=tf.keras.losses.CategoricalCrossentropy(label_smoothing=0.05),   # 0.05: do not be 100% sure
                  metrics=["accuracy"])
    return model


def train_model(X, y, X_dev, y_dev, log_folder):
    """Train until the dev loss stops getting better, and keep the best epoch."""
    model = build_model()
    model.fit(X, tf.keras.utils.to_categorical(y, 10),
              validation_data=(X_dev, tf.keras.utils.to_categorical(y_dev, 10)),
              epochs=40, batch_size=128, verbose=2,
              callbacks=[tf.keras.callbacks.EarlyStopping(patience=8, restore_best_weights=True),
                         tf.keras.callbacks.TensorBoard(log_folder)])
    return model
