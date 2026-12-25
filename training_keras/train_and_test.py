"""Step 3. Train and test the three trials.

    python training_keras/train_and_test.py
    tensorboard --logdir training_keras/logs        then open http://localhost:6006

DEV  = new photos of the people in training. It tells us when to stop.
TEST = a student the model never saw: train on two students, test on the third, and take turns.
A photo where no hand was found counts as WRONG.
"""
import json, os
import numpy as np
import pandas as pd
import tensorflow as tf
from data import LABELS, ROOT, STUDENTS, add_turned_copies, load, numbers
from model import train_model

HERE = f"{ROOT}/training_keras"
TRIALS = {
    "trial1": dict(recording=1, clean=False, hagrid=False, copies=4, turn=15, tilt=0),    # first photos, as they are
    "trial2": dict(recording=2, clean=True, hagrid=False, copies=4, turn=15, tilt=0),     # bad photos recorded again + cleaning
    "trial3": dict(recording=2, clean=True, hagrid=True, copies=4, turn=30, tilt=20),     # + more people + more turning
}
SEEDS = [1, 2, 3]                                   # every training is repeated 3 times, then averaged
own, hagrid = load("own"), load("hagrid")

# p2 recorded yes, no and chest again. "old" = the first photos of those three signs.
old = (own.recording == 1) & (own.person == "p2") & own.label.isin(["yes", "no", "chest"])
FIRST, SECOND = own[own.recording == 1], own[~old]


def accuracy(model, photos):
    """Share of ALL the photos that got the right sign."""
    with_hand = photos[photos.found]
    X, y = numbers(with_hand)
    right = (model.predict(X, verbose=0).argmax(axis=1) == y).sum()
    return right / len(photos)


def train(name, people, seed):
    """Train one model on the photos of these students. Returns the model and its dev photos."""
    trial = TRIALS[name]
    tf.keras.utils.set_random_seed(seed)
    photos = FIRST if trial["recording"] == 1 else SECOND
    photos = photos[photos.person.isin(people)]
    dev = photos.groupby(["person", "label"]).sample(frac=0.15, random_state=seed)
    training = photos.drop(dev.index)
    dev_photos = dev                                # our own dev photos, for the dev accuracy
    if trial["hagrid"]:
        training = pd.concat([training, own[old & own.person.isin(people)], hagrid[hagrid.split == "train"]])
        dev = pd.concat([dev, hagrid[hagrid.split == "dev"]])
    training = training[training.good if trial["clean"] else training.found]

    X, y = add_turned_copies(*numbers(training), trial["copies"], trial["turn"], trial["tilt"])
    X_dev, y_dev = numbers(dev[dev.found])
    model = train_model(X, y, X_dev, y_dev, f"{HERE}/logs/{name}_{'+'.join(people)}_run{seed}")
    return model, dev_photos


if __name__ == "__main__":
    results = {}
    for name in TRIALS:
        dev_scores, test_scores, new_people = [], [], []
        all_photos = FIRST if TRIALS[name]["recording"] == 1 else SECOND
        for seed in SEEDS:
            for student in STUDENTS:
                others = [s for s in STUDENTS if s != student]
                model, dev_photos = train(name, others, seed)
                dev_scores.append(accuracy(model, dev_photos))
                test_scores.append(accuracy(model, all_photos[all_photos.person == student]))
                print(f"{name}, test on {student}, run {seed}: dev {dev_scores[-1]:.1%}, test {test_scores[-1]:.1%}", flush=True)

            model, _ = train(name, STUDENTS, seed)                      # the final model: all three students
            new_people.append(accuracy(model, hagrid[hagrid.split == "test"]))     # tested on strangers
            os.makedirs(f"{HERE}/models", exist_ok=True)
            model.save(f"{HERE}/models/{name}_run{seed}.keras")
        results[name] = dict(dev=np.mean(dev_scores), test=np.mean(test_scores), new_people=np.mean(new_people),
                             test_runs=test_scores, new_people_runs=new_people)
        print(f"\n{name}: DEV {results[name]['dev']:.1%}  TEST {results[name]['test']:.1%}  NEW PEOPLE {results[name]['new_people']:.1%}\n", flush=True)
    json.dump(results, open(f"{HERE}/results.json", "w"), indent=2)
