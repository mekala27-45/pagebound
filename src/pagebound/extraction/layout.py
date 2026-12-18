"""Docling output normalization preserves predicted cells and header ancestry."""
from pagebound.identity import ContractError,digest
from pagebound.geometry import Affine,box_polygon,number,validate_polygon

def _crop_mapping(frame,render):
    """Map an axis-aligned crop's converter units to its full raster."""
    if not isinstance(frame,dict) or set(frame)!={"width","height","raster_bounds"}:
        raise ContractError("Crop frame requires width, height and raster_bounds")
    width,height=number(frame["width"]),number(frame["height"])
    if width<=0 or height<=0:
        raise ContractError("Crop converter dimensions must be positive")
    bounds=frame["raster_bounds"]
    if not isinstance(bounds,(list,tuple)):
        raise ContractError("Crop raster bounds must contain four numbers")
    polygon=validate_polygon(box_polygon(bounds),render["width"],render["height"])
    left,top=polygon[0];right,bottom=polygon[2]
    normalized={"width":width,"height":height,"raster_bounds":[left,top,right,bottom]}
    transform=Affine("converted_crop","raster",(right-left)/width,0,0,(bottom-top)/height,left,top)
    return normalized,transform


def normalize_document(document,render,*,converted_page_number=None,crop_frame=None):
    """Bind one converted page to its source rendering.

    Full-document exports use the physical source page by default. Callers
    converting a single extracted page must explicitly pass page number 1.
    For crop-local boxes, provide converter width/height and the axis-aligned
    crop's [left, top, right, bottom] bounds in full-raster pixels. This explicit
    mapping replaces the full-page transform; never pass already page-mapped boxes.
    """
    source_index=render["physical_page_index"]
    if type(source_index) is not int or source_index<0:
        raise ContractError("Physical page index must be a nonnegative integer")
    page_number=source_index+1 if converted_page_number is None else converted_page_number
    if type(page_number) is not int or page_number<1:
        raise ContractError("Converted page number must be a positive integer")
    crop,crop_transform=_crop_mapping(crop_frame,render) if crop_frame is not None else (None,None)
    result=[]
    for kind in ("texts","tables","pictures"):
        for item in document.get(kind,[]):
            for prov in item.get("prov",[]):
                provenance_page=prov.get("page_no")
                if type(provenance_page) is not int or provenance_page<1:
                    raise ContractError("Provenance page number must be a positive integer")
                if provenance_page!=page_number:continue
                box=prov.get("bbox")
                if not isinstance(box,dict):raise ContractError("Missing bounding box")
                origin=box.get("coord_origin")
                if not isinstance(origin,str) or origin not in ("TOPLEFT","BOTTOMLEFT"):
                    raise ContractError("Unknown bounding box coordinate origin")
                left,top,right,bottom=[number(box.get(k)) for k in ("l","t","r","b")]
                if right<=left or top==bottom:raise ContractError("Bounding box has no positive area")
                if origin=="BOTTOMLEFT":
                    # Scan PDFs are authored at half their raster dimensions.
                    # Rotation may expand them beyond the original source page.
                    height=crop["height"] if crop is not None else (render["height"]/2 if render["rendering"]=="scan" else render["canonical_height"])
                    top,bottom=height-top,height-bottom
                top,bottom=min(top,bottom),max(top,bottom)
                local=[[left,top],[right,top],[right,bottom],[left,bottom]]
                if crop is not None:
                    validate_polygon(local,crop["width"],crop["height"])
                    poly=crop_transform.polygon(local)
                else:
                    t=render["transform"]
                    # Scan conversion yields scan PDF points, not original canonical points.
                    if render["rendering"]=="scan":poly=[[2*x,2*y] for x,y in local]
                    else:poly=[[t["a"]*x+t["c"]*y+t["e"],t["b"]*x+t["d"]*y+t["f"]] for x,y in local]
                validate_polygon(poly,render["width"],render["height"])
                text=item.get("text","");cells=[]
                if kind=="tables":
                    raw=item.get("data",{}).get("table_cells",[])
                    for i,cell in enumerate(raw):
                        parents=[j for j,h in enumerate(raw) if h.get("column_header") and h.get("end_row_offset_idx",0)<=cell.get("start_row_offset_idx",0) and h.get("start_col_offset_idx",0)<=cell.get("start_col_offset_idx",0)<h.get("end_col_offset_idx",0)]
                        cells.append({"id":f"cell-{i}","text":cell.get("text",""),"row_start":cell.get("start_row_offset_idx"),"row_end":cell.get("end_row_offset_idx"),"column_start":cell.get("start_col_offset_idx"),"column_end":cell.get("end_col_offset_idx"),"header_ancestors":[f"cell-{j}" for j in parents],"predicted_header":cell.get("column_header",False),"raw_bbox":cell.get("bbox"),"coordinate_source":"docling_predicted"})
                    text="\n".join("row "+str(c["row_start"])+" col "+str(c["column_start"])+" headers "+",".join(c["header_ancestors"])+": "+c["text"] for c in cells)
                row={"packet_id":render["packet_id"],"page_id":render["page_id"],"rendering":render["rendering"],"render_digest":render["sha256"],"source_digest":render["source_sha256"],"kind":kind,"text":text,"raw_text":item.get("text",""),"cells":cells,"polygon":poly,"image_width":render["width"],"image_height":render["height"],"execution_mode":"learned_extraction"}
                row["converted_page_number"]=page_number
                if crop is not None:
                    row["crop_frame"]={**crop,"raster_bounds":list(crop["raster_bounds"])}
                row["id"]="r-"+digest(row)[:24];result.append(row)
    return result
