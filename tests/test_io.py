from datetime import date
from pathlib import Path

import polars as pl
import pytest

from rdsim.io import Dataset, build_dataset, decode_bytes, infer_types, read_csv_text


def test_decode_utf8_bom_and_cp1252():
    assert decode_bytes("\ufeffEinsätze".encode()) == "Einsätze"
    assert decode_bytes("Einsätze".encode("cp1252")) == "Einsätze"


def test_read_csv_drops_pandas_index(tmp_path: Path):
    p = tmp_path / "x.csv"
    p.write_text(",a,b\n0,1,x\n1,2,\n")
    df = read_csv_text(p)
    assert df.columns == ["a", "b"]
    assert df.dtypes == [pl.String, pl.String]
    assert df["b"].to_list() == ["x", None]


def test_infer_types():
    df = pl.DataFrame(
        {
            "planning_room_id": ["01100101", "01100102"],
            "mission_date": ["2024-01-01", "2024-01-02"],
            "mission_created_month": ["2024-01", "2024-02"],
            "flag": ["True", "False"],
            "response_time": ["557.0", None],
            "response_time_ems_critical_median": ["573.0", "560.0"],
            "mittel": ["1.5", "2"],
            "plain_int": ["1", "2"],
            "name": ["Mitte", "Pankow"],
        },
        schema={
            k: pl.String
            for k in [
                "planning_room_id",
                "mission_date",
                "mission_created_month",
                "flag",
                "response_time",
                "response_time_ems_critical_median",
                "mittel",
                "plain_int",
                "name",
            ]
        },
    )
    out = infer_types(df)
    assert out.schema == {
        "planning_room_id": pl.String,  # leading zero kept
        "mission_date": pl.Date,
        "mission_created_month": pl.Date,
        "flag": pl.Boolean,
        "response_time": pl.Int64,  # "557.0" → 557
        "response_time_ems_critical_median": pl.Float64,  # median stays float
        "mittel": pl.Float64,
        "plain_int": pl.Int64,
        "name": pl.String,
    }
    assert out["planning_room_id"][0] == "01100101"
    assert out["mission_created_month"][1] == date(2024, 2, 1)
    assert out["response_time"].to_list() == [557, None]


def test_build_dataset_concats_years_with_path_columns(tmp_path: Path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d/data_2018.csv").write_text("planning_room_id,n\n01000001,5\n")
    (tmp_path / "d/data_2019.csv").write_text("planning_room_id,n,neu\n01000001,7,1.5\n")
    (tmp_path / "d/data_2017.csv").write_text("planning_room_id,n\n")  # header only
    ds = Dataset(
        "t", "d/data_*.csv", "Test", path_columns=r"_(?P<year>\d{4})\.csv$", sort_by=("year",)
    )
    df = build_dataset(ds, raw_dir=tmp_path)
    assert df.columns == ["year", "planning_room_id", "n", "neu"]
    assert df["year"].to_list() == [2018, 2019]
    assert df["planning_room_id"].to_list() == ["01000001", "01000001"]
    assert df["neu"].to_list() == [None, 1.5]


def test_build_dataset_missing_files(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        build_dataset(Dataset("t", "nope/*.csv", "Test"), raw_dir=tmp_path)
