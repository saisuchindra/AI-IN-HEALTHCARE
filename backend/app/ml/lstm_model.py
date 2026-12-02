"""Configurable TensorFlow/Keras LSTM architecture for EEG seizure classification."""

from dataclasses import asdict, dataclass
from typing import Literal

import tensorflow as tf


@dataclass
class LSTMConfig:
    """Hyperparameters and architecture configuration for the EEG LSTM model."""

    sequence_length: int = 178
    n_features: int = 1
    num_classes: int = 2
    classification_mode: Literal["binary", "multiclass"] = "binary"
    lstm_units_1: int = 64
    lstm_units_2: int = 32
    dropout_rate: float = 0.3
    dense_units: int = 32
    learning_rate: float = 0.001

    def to_dict(self) -> dict:
        return asdict(self)


def build_lstm_model(config: LSTMConfig) -> tf.keras.Model:
    """
    Build and compile the two-layer LSTM neural network for 178-step EEG windows.

    Architecture:
      Input (178, 1) -> LSTM(64, return_sequences=True) -> Dropout
      -> LSTM(32) -> Dropout -> Dense(32, relu) -> Output
    """
    inputs = tf.keras.Input(shape=(config.sequence_length, config.n_features), name="eeg_sequence")
    x = tf.keras.layers.LSTM(
        config.lstm_units_1,
        return_sequences=True,
        name="lstm_1",
    )(inputs)
    x = tf.keras.layers.Dropout(config.dropout_rate, name="dropout_1")(x)
    x = tf.keras.layers.LSTM(
        config.lstm_units_2,
        return_sequences=False,
        name="lstm_2",
    )(x)
    x = tf.keras.layers.Dropout(config.dropout_rate, name="dropout_2")(x)
    x = tf.keras.layers.Dense(config.dense_units, activation="relu", name="dense_relu")(x)

    if config.classification_mode == "binary":
        outputs = tf.keras.layers.Dense(1, activation="sigmoid", name="output")(x)
        loss = "binary_crossentropy"
    else:
        outputs = tf.keras.layers.Dense(config.num_classes, activation="softmax", name="output")(x)
        loss = "sparse_categorical_crossentropy"

    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="eeg_lstm_classifier")
    optimizer = tf.keras.optimizers.Adam(learning_rate=config.learning_rate)
    model.compile(optimizer=optimizer, loss=loss, metrics=["accuracy"])
    return model
