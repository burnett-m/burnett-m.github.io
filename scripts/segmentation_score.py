import csv
import os
import subprocess
import shutil
import zipfile
import geopandas as gpd
gpd.options.io_engine = "pyogrio"
import numpy as np
import pandas as pd
import argparse
import sys
import boto3
from botocore.exceptions import ClientError
from urllib.parse import urlparse
from tempfile import TemporaryDirectory
from sklearn.preprocessing import MinMaxScaler
from sklearn.base import clone
from sklearn.metrics import f1_score
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier, GradientBoostingClassifier
from xgboost import XGBClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score
from sklearn.metrics import confusion_matrix as cm
from segmentation_utils import *
from LasFromPoly_py import main as las_from_poly, safe_name

# Linux build of LasToLocalCoords, copied into the image next to this script
LAS_TO_LOCAL_TXT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "LasToLocalTXT")
SCORE_FIELD = "SEG_SCORE"   # new shapefile field (shapefile field names max 10 characters)


def segmentation_score(poly_to_process, s3_bucket, lazRemote, segRemote, outLocal, OutDir, allStems_df_trainingDir, s3):
    def split_s3_uri(uri):
        """'s3://bucket/some/prefix' -> ('bucket', 'some/prefix')"""
        p = urlparse(uri)
        if p.scheme != "s3":
            raise ValueError(f"Not an s3:// path: {uri}")
        return p.netloc, p.path.lstrip("/")
    def s3_exists(uri):
        bucket, key = split_s3_uri(uri)
        try:
            s3.head_object(Bucket=bucket, Key=key)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise                            # permissions or other errors shouldn't look like "missing"
    def pick_zip_s3(remote_dir, base):
        """Return the s3:// URI of {base}_s1.zip if it exists, otherwise {base}_s2.zip."""
        remote_dir = remote_dir.rstrip("/")
        for suffix in ("InitialShapes_s1.zip", "_S2.zip"):
            uri = f"{remote_dir}/{base}{suffix}"
            if s3_exists(uri):
                return uri
        raise FileNotFoundError(f"Neither {base}InitialShapes_s1.zip nor {base}_S2.zip in {remote_dir}/")

    temp_shp_path = pick_zip_s3(segRemote, poly_to_process)

    # Everything is done in local folders (LAStools-style tools, laspy, os.listdir
    # can't use s3:// paths); all results go to local_results and are uploaded at
    # the end to s3://{s3_bucket}/{OutDir}/{poly_to_process}/.
    laz_uri       = f"{lazRemote.rstrip('/')}/{poly_to_process}.laz"
    local_laz     = os.path.join(outLocal, f"{poly_to_process}.laz")
    local_zip     = os.path.join(outLocal, os.path.basename(temp_shp_path))
    local_out     = os.path.join(outLocal, f"{poly_to_process}")
    local_results = os.path.join(outLocal, f"{poly_to_process}_results")
    scored_dir    = os.path.join(outLocal, f"{poly_to_process}_scored")
    out_prefix    = f"{OutDir.rstrip('/')}/{poly_to_process}"

    # 1. Download the tile + segmentation zip and extract one point cloud per shape
    try:
        for uri, local in ((laz_uri, local_laz), (temp_shp_path, local_zip)):
            bucket, key = split_s3_uri(uri)
            print(f"Downloading {uri}")
            s3.download_file(bucket, key, local)
        las_from_poly([local_zip, local_laz, "-o", local_out, "--id-field", "UNIQUE_ID"])
    # LasFromPoly stops with sys.exit() on bad input, which raises SystemExit, not Exception
    except (Exception, SystemExit) as e:
        print(f"Error extracting points for {poly_to_process} ({temp_shp_path}): {e}")
        return

    # 2. Prepare LAS files for processing (convex hull per shape)
    LASandSHP_prep(local_out)

    # 3. Run LasToLocalTXT on every LAS + convex hull pair
    print("--- Processing LasFromCoords ---")
    if not os.path.exists(LAS_TO_LOCAL_TXT):
        raise FileNotFoundError(f"{LAS_TO_LOCAL_TXT} not found -- COPY it into the image next to segmentation_score.py")
    os.makedirs(os.path.join(local_out, "_"), exist_ok=True)
    lasFiles = [os.path.join(local_out, file) for file in os.listdir(local_out) if file.endswith(".las")]
    heightThresh = "0.0" # Predefined threshold
    # Produce dictionary with all LAS and SHP files
    file_dict = dict()
    for file in lasFiles:
        if os.path.exists(file) and os.path.exists(file.replace(".las", ".shp")):
            file_dict[file] = file.replace(".las", ".shp")
        else:
            print(f"File: {file} has no shapefile of a convex hull.")
    for lasF, shpF in tqdm.tqdm(file_dict.items()):
        try:
            arg = [LAS_TO_LOCAL_TXT, lasF, shpF, os.path.join(local_out, "_"), heightThresh]
            command = subprocess.Popen(arg) # Run command
            return_code = command.wait()
        except Exception as e:
            print(f"Failed Seg the Las {lasF} due to {e}.")
            continue
        if return_code != 0:
            print(f"{shpF}: {str(return_code)}.") # if return_code is 0, then correctly output the txt

    # 4. Descriptors for this tile -> local_results/all_stems.csv
    voxel_descriptors(local_out, local_results)

    # 5. Training set: download the training CSVs into a local folder first
    #    (once per container, not per tile).
    local_training = os.path.join(outLocal, "trainingSet")
    if not os.path.isdir(local_training):
        os.makedirs(local_training)
        train_bucket, train_prefix = split_s3_uri(allStems_df_trainingDir)
        train_prefix = train_prefix.rstrip("/") + "/"
        n_csv = 0
        for page in s3.get_paginator("list_objects_v2").paginate(Bucket=train_bucket, Prefix=train_prefix):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                # only CSVs directly in the folder (skips sub-folders and e.g. the .exe)
                if key.endswith(".csv") and "/" not in key[len(train_prefix):]:
                    s3.download_file(train_bucket, key, os.path.join(local_training, os.path.basename(key)))
                    n_csv += 1
        print(f"Downloaded {n_csv} training CSV(s) from {allStems_df_trainingDir}")
        if n_csv == 0:
            raise FileNotFoundError(f"No .csv files found in {allStems_df_trainingDir}")
    allStems_df_training = prepare_trainingSet(local_training, print_messages=False)

    # Drop unnecessary columns
    nunique = allStems_df_training.nunique()
    cols_to_drop = nunique[nunique == 1].index
    allStems_df_training = allStems_df_training.drop(cols_to_drop, axis=1)
    # Set up for modelling
    training_Descriptors = allStems_df_training.drop(columns=["BOX", "Label"])
    training_Labels = allStems_df_training['Label']
    train_columns = training_Descriptors.columns   # the exact columns the scaler and model are fitted on
    # Scaling the data based on minMax values
    min_max_scaler = MinMaxScaler()
    min_max_scaler.fit(training_Descriptors)
    training_Descriptors_scaled = min_max_scaler.transform(training_Descriptors)
    # Transform to arrays
    train_descriptors = np.array(training_Descriptors_scaled)
    train_labels = np.array(training_Labels)

    # 6. Model: train every classifier, keep the best
    testSize = 0.3
    SELECTION_METRIC = "f1_macro"   # "f1_macro" (balanced across Rejected/Approved) or "accuracy"
    REFIT_ON_ALL = True             # retrain the winner on all labelled data once it's chosen

    classifiers = {
        "RandomForest": RandomForestClassifier(n_estimators=100, random_state=0),
        "GradientBoosting": GradientBoostingClassifier(n_estimators=100, learning_rate=1.0, max_depth=1, random_state=0),
        "HistGradientBoosting": HistGradientBoostingClassifier(max_iter=1000),
        "XGBoost": XGBClassifier(objective="binary:logistic", random_state=42),
    }
    # One split shared by every classifier, so they're compared on the same test set.
    # stratify keeps the Rejected/Approved ratio the same in train and test.
    X_train, X_test, y_train, y_test = train_test_split(
        train_descriptors, train_labels, test_size=testSize, random_state=42, stratify=train_labels)

    scores = {}
    for name, clf in classifiers.items():
        print(f"Training {name} classifier...")
        clf.fit(X_train, y_train)
        y_pred = clf.predict(X_test)
        print(f"Results for {name} classifier:")
        evaluate_model(y_test, y_pred)
        if SELECTION_METRIC == "accuracy":
            scores[name] = accuracy_score(y_test, y_pred)
        else:
            scores[name] = f1_score(y_test, y_pred, average="macro")
        print(f"{SELECTION_METRIC}: {scores[name]:.4f}\n")

    # Pick the winner
    best_name = max(scores, key=scores.get)
    print("=== Classifier ranking ===")
    for name, s in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
        print(f"  {name:<22} {s:.4f}{'  <-- best' if name == best_name else ''}")
    best_clf = classifiers[best_name]
    if REFIT_ON_ALL:
        best_clf = clone(best_clf).fit(train_descriptors, train_labels)
        print(f"Refitted {best_name} on all {len(train_labels)} labelled samples.")

    # 7. Apply the model to this tile's segments
    allStems_df = pd.read_csv(os.path.join(local_results, "all_stems.csv"))
    print(allStems_df.shape)

    plotScore_dict = {}   # {UNIQUE_ID: probability the segment is Approved}
    if allStems_df.empty:
        print(f"No segments with descriptors for {poly_to_process} -- nothing to score")
    else:
        for col in allStems_df.columns:
            if col != "BOX":  # Skip the "BOX" column
                allStems_df[col] = allStems_df[col].apply(complex_to_float)

        allStems_testing_BOX = allStems_df["BOX"].astype(str).str.lstrip("_") # Remove the leading underscore for matching

        # Use exactly the training columns, in the training order -- the scaler and
        # model require it. Columns missing from this tile are filled with 0.
        missing = [c for c in train_columns if c not in allStems_df.columns]
        if missing:
            print(f"WARNING: {len(missing)} training column(s) missing from this tile, filled with 0: {missing}")
        testing_X = allStems_df.reindex(columns=train_columns).fillna(0)
        testing_descriptors = min_max_scaler.transform(testing_X) # Use training set minMax values to scale the testing data

        test_proba = best_clf.predict_proba(testing_descriptors)[:, 1]   # probability of class 1 (Approved)

        # Display results
        n_seg = len(test_proba)
        for t in (0.5, 0.6, 0.7, 0.8, 0.9):
            k = int((test_proba > t).sum())
            print(f"{k} segments are above {int(t * 100)}%. {k / n_seg * 100:.2f}% of segmentation.")

        plotScore_dict = {box: float(p) for box, p in zip(allStems_testing_BOX, test_proba)}

    # 8. Scores as CSV
    with open(os.path.join(local_results, "segmentation_score.csv"), "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["ID", "value"])          # header row; delete this line if you don't want one
        for key, value in plotScore_dict.items():
            writer.writerow([key, value])

    # 9. Add the score to the segmentation shapefile and zip it again
    with zipfile.ZipFile(local_zip) as zf:
        shp_members = [m for m in zf.namelist() if m.lower().endswith(".shp")]
    if not shp_members:
        print(f"WARNING: no .shp inside {os.path.basename(local_zip)} -- scored shapefile not written")
    else:
        if len(shp_members) > 1:
            print(f"WARNING: {len(shp_members)} shapefiles in {os.path.basename(local_zip)}; scoring {shp_members[0]} only")
        shp_member = shp_members[0]
        shapes = gpd.read_file(f"/vsizip/{local_zip}/{shp_member}")

        # LasFromPoly named each extracted cloud safe_name(UNIQUE_ID), so match on that
        shape_ids = shapes["UNIQUE_ID"].map(safe_name)
        shapes[SCORE_FIELD] = shape_ids.map(plotScore_dict)   # empty where a shape has no score
        print(f"{int(shapes[SCORE_FIELD].notna().sum())} of {len(shapes)} shapes have a {SCORE_FIELD}")

        os.makedirs(scored_dir, exist_ok=True)
        shp_name = os.path.splitext(os.path.basename(shp_member))[0]
        shapes.to_file(os.path.join(scored_dir, f"{shp_name}.shp"))

        scored_zip = os.path.join(local_results, os.path.basename(local_zip))   # same zip name as the input
        with zipfile.ZipFile(scored_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in os.listdir(scored_dir):
                zf.write(os.path.join(scored_dir, f), arcname=f)

    # 10. Upload everything in local_results to s3://{s3_bucket}/{OutDir}/{poly_to_process}/
    for name in os.listdir(local_results):
        s3.upload_file(os.path.join(local_results, name), s3_bucket, f"{out_prefix}/{name}")
    print(f"Uploaded results to s3://{s3_bucket}/{out_prefix}/")

    # Free disk space before the next tile (the training set is kept for reuse)
    for path in (local_laz, local_zip):
        if os.path.exists(path):
            os.remove(path)
    for folder in (local_out, local_results, scored_dir):
        shutil.rmtree(folder, ignore_errors=True)


def main():
    ############################

    # Checks for sufficient number of arguments and exits if untrue
    if len(sys.argv) < 8:
        print('Usage:  segmentation_score.py s3Bucket laz_dir segmentation_dir output_dir allStems_df_trainingDir filesToProcessList NumFilesToProcessPerContainer')
        exit(-1)

    # Adds and sets up arguments with help information to the stage1_QC_batch.py script
    ap = argparse.ArgumentParser()
    ap.add_argument('s3_bucket', help='Name of bucket that contains source DEM/DSM and config')
    ap.add_argument("laz_dir", type=str, help="Main directory containing LAZ files.")
    ap.add_argument("segmentation_dir", type=str, help="Main directory containing segmentation files.")
    ap.add_argument("OutDir", type=str, help="Output directory.")
    ap.add_argument("allStems_df_trainingDir", type=str, help="Directory containing all training data.")
    ap.add_argument('filesToProcessList', help='filename of filesToProcessList on the S3')
    ap.add_argument('num_files_to_Process', help='number of files to process with this container instance',type=int)


    # parses the arguments and makes them available for use
    args = ap.parse_args()

    d = vars(args)
    for key in d:
        print(key, ":", d[key])

    # Set up the file index based on the array index  and the number of files to process argument
    if "AWS_BATCH_JOB_ARRAY_INDEX" in os.environ:
        sys.stdout.write("AWS_BATCH_JOB_ARRAY_INDEX : " + os.environ.get('AWS_BATCH_JOB_ARRAY_INDEX') + "\n")
        sys.stdout.flush()
        fileIndexS = os.environ.get('AWS_BATCH_JOB_ARRAY_INDEX')
        fileIndex = int(fileIndexS) * args.num_files_to_Process
    else:
        fileIndex = 0

    # Store s3 bucket name in the input_bucket variable
    input_bucket=args.s3_bucket

    s3 = boto3.client('s3')

    # List files in directory
    response = s3.list_objects_v2(Bucket=input_bucket, Prefix=args.filesToProcessList.rsplit('/', 1)[0]+'/')
    if 'Contents' in response:
        print(f"Files in {args.laz_dir}:")
        for obj in response['Contents']:
            print(obj['Key'])

    # Download the filestoprocess list
    if len(args.filesToProcessList) > 0: # Exclude base folder name from model folder download
        try:
            s3.download_file(input_bucket, args.filesToProcessList, os.path.basename(args.filesToProcessList), ExtraArgs={'RequestPayer':'requester'})
        except:
            print("Could not download filesToProcessList " + input_bucket + "/" + args.filesToProcessList)
            exit(-1)
        else:
            print("Downloaded filesToProcessList " + input_bucket + "/" + args.filesToProcessList + "\n")

    if os.path.isfile(os.path.basename(args.filesToProcessList)) > 0:
        list_file = open(os.path.basename(args.filesToProcessList), 'r')
        standID_list = list_file.read().splitlines()

    # Compute the paths
    lazRemote = f"s3://{args.s3_bucket}/{args.laz_dir}"
    segRemote = f"s3://{args.s3_bucket}/{args.segmentation_dir}"
    outLocal = TemporaryDirectory() # add delete=False argument for debug
    print(f"Using temp directory {outLocal} for output")
    trainingRemote = f"s3://{args.s3_bucket}/{args.allStems_df_trainingDir}"

    for x in range(args.num_files_to_Process):
        if fileIndex + x < len(standID_list):
            poly_to_process = standID_list[fileIndex + x]
            poly_to_process = poly_to_process.replace(".laz","").replace(".las","")
            print(f"Processing {poly_to_process} from index {fileIndex + x}")
            segmentation_score(poly_to_process, args.s3_bucket, lazRemote, segRemote, outLocal.name, args.OutDir, trainingRemote, s3)


if __name__ == "__main__":
    main()
